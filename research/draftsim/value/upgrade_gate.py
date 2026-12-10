"""WORTH IN WINS: THE RESEARCH GATES (Lane 331, docs/research/2026-12-10-nfl-draft-wins-worth-preregistration.md
section 3): the live wins fit, gate 1 (round 3's draft-window trade gate with the current reference and with the
rule) and gate 2 (Lane 328's seven veteran quarterback trades, each club's frame as of the trade). Gates 3 to 6 read
the engine on a dev pack. Publishes nothing.

The current reference is the dollar-line worth and today's need frames; the rule is worth in wins (the live fit,
held by every past pack, 2.6), Lane 329's upgrade frames with r = 1 and the free-agency share.
"""

import json
import logging
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from sqlalchemy import Connection

from research.draftsim.value.build import Core, fit_curve_from, fit_persistence_from, future_pick, wins_fit
from research.draftsim.value.frame import Asset, Frame, PickAsset, frame_gain
from research.draftsim.value.gm import margins
from research.draftsim.value.load import PackInputs, draft_selections, load_inputs, trades_between
from research.draftsim.value.money import FREE_AGENCY_SHARE
from research.draftsim.value.onfield import onfield_values
from research.draftsim.value.qb_trades import QbTrade, TradeItem, select_trades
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
from research.draftsim.value.upgrade import player_asset_from, upgrade_frames
from research.draftsim.value.wins import WinsFit

LOG: Final = logging.getLogger(__name__)
REAL_THRESHOLD: Final = 0.80
LOPSIDED_THRESHOLD: Final = 0.95
QB_TRADES_NEEDED: Final = 5
FUTURE_DRAFTS: Final = 2
CURRENT: Final = "current"
RULE: Final = "rule"
PACK_DRAFT: Final = LIVE_DRAFT + 1  # the 2027 pack whose wins fit every past pack holds

Frames = tuple[Mapping[str, Frame], Frame]


@dataclass(frozen=True)
class Reading:
    """One run's lens on a past pack: its core and how its frames are made."""

    core: Core
    frames: Callable[[Sequence[BoardPlace] | None], Frames]
    pfr_to_gsis: Mapping[str, str]


def readings(inputs: PackInputs, lens: GateLens, wins: WinsFit) -> dict[str, Reading]:
    """The current reference and the rule on one past pack's inputs."""
    current = gate_core(inputs, lens)
    rule = gate_core(inputs, lens, wins)
    return {
        CURRENT: Reading(
            current, lambda board: (team_frames(current, board), neutral_frame(current)), inputs.pfr_to_gsis
        ),
        RULE: Reading(rule, lambda board: upgrade_frames(rule, board, FREE_AGENCY_SHARE), inputs.pfr_to_gsis),
    }


# --- gate 1 ---


def _gate_pair(
    conn: Connection, draft: int, lens: GateLens, wins: WinsFit, rngs: Mapping[str, random.Random]
) -> dict[str, DraftGate]:
    reads = readings(load_inputs(conn, draft, pack_day(draft)), lens, wins)
    board = board_places(conn, draft)
    trades = trades_between(conn, *window(draft))
    selections = draft_selections(conn, draft)
    out: dict[str, DraftGate] = {}
    for name, reading in reads.items():
        frames, neutral = reading.frames(board)
        offers = lopsided_offers(reading.core, selections, rngs[name], LOPSIDED_PER_DRAFT, frames)
        priced, dropped, premiums = price_trades(reading.core, trades, reading.pfr_to_gsis, frames, neutral)
        out[name] = DraftGate(draft, priced, dropped, offers, premiums)
    LOG.info("gate 1 %s: %s trades priced", draft, len(out[CURRENT].trades))
    return out


def _pairs(conn: Connection, lens: GateLens, wins: WinsFit) -> tuple[list[dict[str, DraftGate]], str | None]:
    """Round 3's drafts, each run from its own generator on round 3's seed; 2015 alone may fall away."""
    rngs = {CURRENT: random.Random(LOPSIDED_SEED), RULE: random.Random(LOPSIDED_SEED)}
    out: list[dict[str, DraftGate]] = []
    note: str | None = None
    for draft in (*FIT_DRAFTS, *TEST_DRAFTS):
        if draft != FIRST_FIT_DRAFT:
            out.append(_gate_pair(conn, draft, lens, wins, rngs))
            continue
        try:
            first = _gate_pair(conn, draft, lens, wins, rngs)
        except (KeyError, ValueError) as error:
            note = f"the {draft} pack could not be built: {error}"
            continue
        if first[CURRENT].trades:
            out.append(first)
        else:
            note = f"the {draft} pack priced no trade"
    return out, note


def gate1_verdict(current: TradeGateResult, rule: TradeGateResult) -> dict[str, Any]:
    """Section 3 gate 1, with the fallback fixed in the preregistration."""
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


def _board_for(conn: Connection, trade: QbTrade) -> Sequence[BoardPlace] | None:
    year = trade.trade_date.year
    if not any(i.is_pick and i.pick_season == year and i.pick_number for i in trade.items):
        return None
    return board_places(conn, year) or None


def _sides(trade: QbTrade, assets: Sequence[Asset | None], club: str) -> tuple[list[Asset], list[Asset]]:
    receives = [a for i, a in zip(trade.items, assets, strict=True) if a is not None and i.received == club]
    sends = [a for i, a in zip(trade.items, assets, strict=True) if a is not None and i.gave == club]
    return receives, sends


def _qb_trade(
    conn: Connection, trade: QbTrade, lens: GateLens, wins: WinsFit, margin_of: Mapping[str, MarginOf]
) -> dict[str, Any]:
    reads = readings(load_inputs(conn, trade.trade_date.year, trade.moment), lens, wins)
    board = _board_for(conn, trade)
    year = trade.trade_date.year
    out: dict[str, Any] = {**trade.payload(), "priced": True}
    for name, reading in reads.items():
        assets = [price_item(reading.core, i) for i in trade.items]
        if any(a is None for a in assets):
            return {**trade.payload(), "priced": False}
        frames, neutral = reading.frames(board)
        sides = {}
        for club in (trade.receiver, trade.sender):
            receives, sends = _sides(trade, assets, club)
            gain = frame_gain(frames[club], receives, sends)
            m = margin_of[name](year, club)
            sides[club] = {"gain": round(gain, 3), "margin": m, "accepts": gain > m,
                           "neutral": round(frame_gain(neutral, receives, sends), 3)}  # fmt: skip
        picks = [
            a for i, a in zip(trade.items, assets, strict=True) if isinstance(a, PickAsset) and i.gave == trade.receiver
        ]
        given = frame_gain(neutral, picks, [])
        out[name] = {"receiver": sides[trade.receiver], "sender": sides[trade.sender],
                     "picks_given_neutral": round(given, 3),
                     "picks_given_firsts": round(given / mean_next_first(reading.core, neutral), 3)}  # fmt: skip
    return out


def gate2(trades: Sequence[dict[str, Any]], name: str) -> dict[str, Any]:
    priced = [t for t in trades if t["priced"]]
    receivers = sum(t[name]["receiver"]["accepts"] for t in priced)
    senders = sum(t[name]["sender"]["accepts"] for t in priced)
    return {"priced": len(priced), "receiver_accepts": receivers, "sender_accepts": senders,
            "passed": receivers >= QB_TRADES_NEEDED and senders >= QB_TRADES_NEEDED}  # fmt: skip


# --- the run ---


def _result_payload(result: TradeGateResult) -> dict[str, Any]:
    return {k: v for k, v in asdict(result).items() if k != "overpayments"}


def run_wins_gates(conn: Connection, now: datetime, results_path: Path | None) -> dict[str, Any]:
    """The live wins fit, gate 1 and gate 2, written to `results_path`."""
    live_pack = load_inputs(conn, PACK_DRAFT, now)
    wins = wins_fit(live_pack)
    live = load_inputs(conn, LIVE_DRAFT, now)
    lens = GateLens(fit_curve_from(live.draft_picks, onfield_values(live.seasons), LIVE_DRAFT),
                    fit_persistence_from(live.games))  # fmt: skip
    pairs, note = _pairs(conn, lens, wins)
    fit = frozenset(p[CURRENT].draft for p in pairs if p[CURRENT].draft in FIT_DRAFTS)
    test = frozenset(TEST_DRAFTS)
    results = {name: judge([p[name] for p in pairs], fit, test) for name in (CURRENT, RULE)}
    margin_of = {
        name: _margin_reader(results[name], [t for p in pairs for t in p[name].trades]) for name in (CURRENT, RULE)
    }
    qb = [_qb_trade(conn, t, lens, wins, margin_of) for t in select_trades(conn)]
    summary: dict[str, Any] = {
        "wins": wins.payload(),
        "free_agency_share": FREE_AGENCY_SHARE,
        "gate1": {"first_fit_draft_note": note, CURRENT: _result_payload(results[CURRENT]),
                  RULE: _result_payload(results[RULE]), **gate1_verdict(results[CURRENT], results[RULE])},
        "gate2": {"trades": qb, CURRENT: gate2(qb, CURRENT), RULE: gate2(qb, RULE)},
    }  # fmt: skip
    if results_path is not None:
        results_path.write_text(json.dumps(summary, indent=2, sort_keys=True, default=float) + "\n")
    return summary
