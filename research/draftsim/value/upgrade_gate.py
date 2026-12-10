"""THE UPGRADE RULE'S RESEARCH GATES (Lane 329, docs/research/2026-12-10-nfl-draft-upgrade-value-preregistration.md
section 4; Lane 332, docs/research/2026-12-10-nfl-draft-contract-worth-preregistration.md section 6): gate 1
(round 3's draft-window trade gate with the reference and with the rule) and gate 2 (Lane 328's seven veteran
quarterback trades, each club's frame as of the trade), the rule reading section 2's trade worth and the trade
terms (`trade_terms.TradeTerms`: the position premiums, the free-agency share and, Lane 333, the seller rule in a
rebuild club's frame). Lane 333 (docs/research/2026-12-10-nfl-draft-qb-prices-preregistration.md section 6) lowers
gate 2's receivers to 4 of 7. Gates 3 to 6 read the engine on a dev pack. Publishes nothing.
"""

import json
import logging
import random
from collections.abc import Callable, Mapping, MutableMapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime
from pathlib import Path
from typing import Any, Final

from sqlalchemy import Connection

from research.draftsim.value.build import Core, fit_curve_from, fit_persistence_from, future_pick
from research.draftsim.value.frame import Asset, Frame, PickAsset, PlayerAsset, frame_gain
from research.draftsim.value.gm import margins
from research.draftsim.value.load import draft_selections, load_inputs, trades_between
from research.draftsim.value.onfield import onfield_values
from research.draftsim.value.qb_trades import TradeItem, VeteranTrade, quarterback_trades, select_trades
from research.draftsim.value.round3 import FIRST_FIT_DRAFT, FIT_DRAFTS, LIVE_DRAFT, TEST_DRAFTS, board_places
from research.draftsim.value.target import BoardPlace, team_frames
from research.draftsim.value.teams_codes import NFLVERSE_TEAMS
from research.draftsim.value.trade_gate import (
    LOPSIDED_PER_DRAFT,
    LOPSIDED_SEED,
    DraftGate,
    GateLens,
    PricedTrade,
    TradeGateResult,
    gate_core,
    judge,
    lopsided_offers,
    neutral_frame,
    pack_day,
    price_trades,
    window,
)
from research.draftsim.value.trade_terms import TradeTerms
from research.draftsim.value.upgrade import player_asset_from, upgrade_frames

LOG: Final = logging.getLogger(__name__)
REAL_THRESHOLD: Final = 0.80
LOPSIDED_THRESHOLD: Final = 0.95
SENDERS_NEEDED: Final = 5
# Lane 333 section 6: lowered from 5, because the founder's prices sit below some real packages.
RECEIVERS_NEEDED: Final = 4
FUTURE_DRAFTS: Final = 2
CURRENT: Final = "current"
RULE: Final = "rule"


# --- gate 1 ---


@dataclass(frozen=True)
class GatePair:
    current: DraftGate
    rule: DraftGate


def _gate_pair(conn: Connection, draft: int, lens: GateLens, terms: TradeTerms, rng: random.Random) -> GatePair:
    inputs = load_inputs(conn, draft, pack_day(draft))
    core = gate_core(inputs, lens)
    board = board_places(conn, draft)
    trades = trades_between(conn, *window(draft))
    frames = team_frames(core, board)
    offers = lopsided_offers(core, draft_selections(conn, draft), rng, LOPSIDED_PER_DRAFT, frames)
    priced, dropped, premiums = price_trades(core, trades, inputs.pfr_to_gsis, frames)
    rule_frames, rule_neutral = upgrade_frames(core, board, terms)
    rule_priced, _d, _p = price_trades(core, trades, inputs.pfr_to_gsis, rule_frames, rule_neutral)
    LOG.info("gate 1 %s: %s trades priced, %s dropped", draft, len(priced), dropped)
    return GatePair(DraftGate(draft, priced, dropped, offers, premiums), DraftGate(draft, rule_priced, dropped, offers))


def _pairs(conn: Connection, lens: GateLens, terms: TradeTerms) -> tuple[list[GatePair], str | None]:
    """Round 3's drafts from one generator; 2015 alone may fall away (its preregistration §3)."""
    rng = random.Random(LOPSIDED_SEED)
    out: list[GatePair] = []
    note: str | None = None
    for draft in (*FIT_DRAFTS, *TEST_DRAFTS):
        if draft != FIRST_FIT_DRAFT:
            out.append(_gate_pair(conn, draft, lens, terms, rng))
            continue
        try:
            first = _gate_pair(conn, draft, lens, terms, rng)
        except (KeyError, ValueError) as error:
            note = f"the {draft} pack could not be built: {error}"
            continue
        if first.current.trades:
            out.append(first)
        else:
            note = f"the {draft} pack priced no trade"
    return out, note


def gate1_verdict(current: TradeGateResult, rule: TradeGateResult) -> dict[str, Any]:
    """Section 4 gate 1, with the fallback fixed in the preregistration."""
    fallback = current.real_rate < REAL_THRESHOLD and rule.real_rate < REAL_THRESHOLD
    if fallback:
        passed = rule.real_rate >= current.real_rate and rule.lopsided_rate >= LOPSIDED_THRESHOLD
    else:
        passed = rule.real_rate >= REAL_THRESHOLD and rule.lopsided_rate >= LOPSIDED_THRESHOLD
    return {"fallback_rule": fallback, "passed": passed}


# --- gate 2 ---


def _pick(core: Core, item: TradeItem) -> PickAsset | None:
    year = core.fits.draft_year
    season, round_number = item.pick_season, item.pick_round
    if season is None or round_number is None:
        return None
    if season == year and item.pick_number is not None and item.pick_number in core.slot_value:
        return PickAsset(f"{year}:{item.pick_number}", core.slot_value[item.pick_number], item.pick_number)
    if year <= season <= year + FUTURE_DRAFTS:
        _expected, surplus = future_pick(core, season, round_number, item.original_team)
        return PickAsset(f"{season}:{round_number}:{item.original_team}", tuple(surplus))
    return None


def price_item(core: Core, item: TradeItem) -> Asset | None:
    if item.is_pick:
        return _pick(core, item)
    return player_asset_from(core, item.player_id or "")


def mean_next_first(core: Core, neutral: Frame) -> float:
    season = core.fits.draft_year + 1
    values = [
        sum(w * x for w, x in zip(neutral.weights, future_pick(core, season, 1, team)[1], strict=True))
        for team in NFLVERSE_TEAMS
    ]
    return sum(values) / len(values)


MarginOf = Callable[[int, str], float]


def _margin_reader(result: TradeGateResult, trades: Sequence[PricedTrade]) -> MarginOf:
    def margin(year: int, team: str) -> float:
        before: dict[str, list[float]] = {}
        for trade in trades:
            if trade.draft < year:
                for club, neutral in zip(trade.teams, trade.neutral, strict=True):
                    before.setdefault(club, []).append(-neutral)
        return margins(result.m0, before, NFLVERSE_TEAMS)[team]

    return margin


def board_for(conn: Connection, trade: VeteranTrade) -> Sequence[BoardPlace] | None:
    year = trade.trade_date.year
    if not any(i.is_pick and i.pick_season == year and i.pick_number for i in trade.items):
        return None
    return board_places(conn, year) or None


CoreCache = MutableMapping[date, Core]


def trade_core(conn: Connection, trade: VeteranTrade, lens: GateLens, cores: CoreCache) -> Core:
    """The pack as of the trade's date, one per date."""
    if trade.trade_date not in cores:
        cores[trade.trade_date] = gate_core(load_inputs(conn, trade.trade_date.year, trade.moment), lens)
    return cores[trade.trade_date]


def sides_of(trade: VeteranTrade, assets: Sequence[Asset | None], club: str) -> tuple[list[Asset], list[Asset]]:
    """What a club receives and sends in the trade."""
    pairs = [(i, a) for i, a in zip(trade.items, assets, strict=True) if a is not None]
    return [a for i, a in pairs if i.received == club], [a for i, a in pairs if i.gave == club]


def before_trade(frame: Frame, receives: Sequence[Asset]) -> Frame:
    """The frame with its club as before the trade (Lane 333 amendment A2): a pack as of the trade's date can
    already carry a player the club receives on its books, and a club must not read him against himself."""
    if frame.club is None:
        return frame
    ids = {a.player_id for a in receives if isinstance(a, PlayerAsset)}
    holdings = {pos: {pid: v for pid, v in held.items() if pid not in ids} for pos, held in frame.club.holdings.items()}
    return replace(frame, club=replace(frame.club, holdings=holdings))


def veteran_trade(  # noqa: PLR0913, PLR0917 - the trade, its pack's reads and the margins
    conn: Connection,
    trade: VeteranTrade,
    lens: GateLens,
    terms: TradeTerms,
    margin_of: Mapping[str, MarginOf],
    cores: CoreCache,
) -> dict[str, Any]:
    """Both clubs' gains and verdicts under the reference and under the rule, in the pack as of the trade."""
    core = trade_core(conn, trade, lens, cores)
    assets = [price_item(core, i) for i in trade.items]
    if any(a is None for a in assets):
        return {**trade.payload(), "priced": False}
    board = board_for(conn, trade)
    rule_frames, rule_neutral = upgrade_frames(core, board, terms)
    readings = {CURRENT: (team_frames(core, board), neutral_frame(core)), RULE: (rule_frames, rule_neutral)}
    out: dict[str, Any] = {**trade.payload(), "priced": True, "sender_window": core.teams[trade.sender].window}
    year = trade.trade_date.year
    for name, (frames, neutral) in readings.items():
        sides = {}
        for club in (trade.receiver, trade.sender):
            receives, sends = sides_of(trade, assets, club)
            gain = frame_gain(before_trade(frames[club], receives), receives, sends)
            m = margin_of[name](year, club)
            sides[club] = {"gain": round(gain, 3), "margin": m, "accepts": gain > m,
                           "neutral": round(frame_gain(neutral, receives, sends), 3)}  # fmt: skip
        out[name] = {"receiver": sides[trade.receiver], "sender": sides[trade.sender]}
    picks = [
        a for i, a in zip(trade.items, assets, strict=True) if isinstance(a, PickAsset) and i.gave == trade.receiver
    ]
    given = frame_gain(rule_neutral, picks, [])
    out["picks_given_neutral"] = round(given, 3)
    out["picks_given_firsts"] = round(given / mean_next_first(core, rule_neutral), 3)
    return out


def gate2(trades: Sequence[dict[str, Any]], name: str) -> dict[str, Any]:
    priced = [t for t in trades if t["priced"]]
    receivers = sum(t[name]["receiver"]["accepts"] for t in priced)
    senders = sum(t[name]["sender"]["accepts"] for t in priced)
    return {"priced": len(priced), "receiver_accepts": receivers, "sender_accepts": senders,
            "passed": receivers >= RECEIVERS_NEEDED and senders >= SENDERS_NEEDED}  # fmt: skip


# --- the run ---


def _result_payload(result: TradeGateResult) -> dict[str, Any]:
    return {k: v for k, v in asdict(result).items() if k != "overpayments"}


def live_lens(conn: Connection, now: datetime) -> GateLens:
    """Amendment A3's lens every past pack shares: the live curve and persistence."""
    live = load_inputs(conn, LIVE_DRAFT, now)
    return GateLens(fit_curve_from(live.draft_picks, onfield_values(live.seasons), LIVE_DRAFT),
                    fit_persistence_from(live.games))  # fmt: skip


@dataclass(frozen=True)
class Gate1:
    """Gate 1's run: its summary and the margins gate 2 and the seller fit read."""

    summary: dict[str, Any]
    margin_of: Mapping[str, MarginOf]


def run_gate1(conn: Connection, lens: GateLens, terms: TradeTerms) -> Gate1:
    pairs, note = _pairs(conn, lens, terms)
    fit, test = frozenset(p.current.draft for p in pairs if p.current.draft in FIT_DRAFTS), frozenset(TEST_DRAFTS)
    current = judge([p.current for p in pairs], fit, test)
    rule = judge([p.rule for p in pairs], fit, test)
    margin_of = {
        CURRENT: _margin_reader(current, [t for p in pairs for t in p.current.trades]),
        RULE: _margin_reader(rule, [t for p in pairs for t in p.rule.trades]),
    }
    summary = {"first_fit_draft_note": note, CURRENT: _result_payload(current), RULE: _result_payload(rule),
               **gate1_verdict(current, rule)}  # fmt: skip
    return Gate1(summary, margin_of)


def run_gate2(  # noqa: PLR0913, PLR0917 - the trades, the lens, the terms and the margins
    conn: Connection,
    trades: Sequence[VeteranTrade],
    lens: GateLens,
    terms: TradeTerms,
    margin_of: Mapping[str, MarginOf],
    cores: CoreCache,
) -> dict[str, Any]:
    qb = [veteran_trade(conn, t, lens, terms, margin_of, cores) for t in quarterback_trades(trades)]
    return {"trades": qb, CURRENT: gate2(qb, CURRENT), RULE: gate2(qb, RULE)}


def run_upgrade_gates(conn: Connection, now: datetime, results_path: Path | None, terms: TradeTerms) -> dict[str, Any]:
    """Gate 1 and gate 2 under `terms`, written to `results_path`."""
    lens = live_lens(conn, now)
    one = run_gate1(conn, lens, terms)
    summary: dict[str, Any] = {
        "terms": terms.payload(),
        "gate1": one.summary,
        "gate2": run_gate2(conn, select_trades(conn), lens, terms, one.margin_of, {}),
    }
    if results_path is not None:
        results_path.write_text(json.dumps(summary, indent=2, sort_keys=True, default=float) + "\n")
    return summary
