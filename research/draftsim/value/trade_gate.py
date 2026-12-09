"""THE TRADE GATE (preregistration 2.3, amendment A1).

Per past draft, a pack rebuilt as of April 1 from the same code; every draft-window trade priced in
both teams' frames, and 200 random lopsided offers priced in the losing team's. `m0` is the smallest
grid value at which the even drafts' losing teams decline 95% of the lopsided offers; the real trades
are then judged on all ten drafts at that margin. Gains are computed once and judged per margin.
"""

import random
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Final

from research.draftsim.value.build import Core, PackPlayer, build_core, fit_values, future_pick
from research.draftsim.value.frame import Asset, Frame, PickAsset, PlayerAsset, frame_gain
from research.draftsim.value.future_picks import Persistence
from research.draftsim.value.gm import TradeAsset, margins
from research.draftsim.value.load import PackInputs
from research.draftsim.value.prospects import Curve
from research.draftsim.value.teams_codes import NFLVERSE_TEAMS

GATE_DRAFTS: Final = tuple(range(2016, 2026))
WINDOW_OPENS: Final = (4, 15)
WINDOW_CLOSES: Final = (5, 5)
PACK_DAY: Final = (4, 1)
REAL_ACCEPT_RATE: Final = 0.80
LOPSIDED_DECLINE_RATE: Final = 0.95
LOPSIDED_PER_DRAFT: Final = 200
LOPSIDED_RATIO: Final = 1.25
LOPSIDED_TOLERANCE: Final = 0.02
LOPSIDED_SEED: Final = 20261209
MAX_SIDE_ASSETS: Final = 3
OFFER_TRIES: Final = 20_000
M0_GRID: Final = tuple(i * 0.25 for i in range(25))
LAST_SLOT: Final = 262


@dataclass(frozen=True)
class PricedTrade:
    draft: int
    trade_id: str
    teams: tuple[str, str]
    gains: tuple[float, float]
    neutral: tuple[float, float]


@dataclass(frozen=True)
class Offer:
    draft: int
    loser: str
    gain: float


@dataclass
class DraftGate:
    draft: int
    trades: list[PricedTrade] = field(default_factory=list)
    dropped: int = 0
    offers: list[Offer] = field(default_factory=list)


def _player_asset(player: PackPlayer) -> PlayerAsset:
    lines = player.lines
    return PlayerAsset(
        player.player_id,
        player.position,
        player.worth_by_season,
        tuple(line.cap_number if line else 0.0 for line in lines),
        tuple(line.prorated_bonus if line else 0.0 for line in lines),
        tuple(line is not None for line in lines),
        player.bonus_after_horizon,
    )


def _pick_asset(core: Core, asset: TradeAsset) -> PickAsset | None:
    year = core.fits.draft_year
    if asset.pick_season is None or asset.pick_round is None:
        return None
    if asset.pick_season == year and asset.pick_number is not None and asset.pick_number in core.slot_value:
        return PickAsset(f"{year}:{asset.pick_number}", core.slot_value[asset.pick_number])
    if year <= asset.pick_season <= year + 2:
        _expected, surplus = future_pick(core, asset.pick_season, asset.pick_round, asset.original_team)
        return PickAsset(f"{asset.pick_season}:{asset.pick_round}:{asset.original_team}", tuple(surplus))
    return None


def price_asset(core: Core, asset: TradeAsset, pfr_to_gsis: Mapping[str, str]) -> Asset | None:
    if asset.kind == "pick":
        return _pick_asset(core, asset)
    player = core.players.get(pfr_to_gsis.get(asset.pfr_id or "", ""))
    return _player_asset(player) if player is not None else None


def team_frame(core: Core, team: str) -> Frame:
    pieces = core.teams[team]
    return Frame(pieces.weights, pieces.need)


def neutral_frame(core: Core) -> Frame:
    return Frame(core.neutral_weights, {})


def in_window(day: date, draft: int) -> bool:
    first, last = window(draft)
    return first <= day <= last


def price_trades(
    core: Core, trades: Sequence[TradeAsset], pfr_to_gsis: Mapping[str, str]
) -> tuple[list[PricedTrade], int]:
    draft = core.fits.draft_year
    grouped: dict[str, list[TradeAsset]] = defaultdict(list)
    for asset in trades:
        if in_window(asset.trade_date, draft):
            grouped[asset.trade_id].append(asset)
    priced: list[PricedTrade] = []
    dropped = 0
    for trade_id, assets in sorted(grouped.items()):
        if not any(a.kind == "pick" and a.pick_season == draft for a in assets):
            continue
        teams = sorted({a.gave for a in assets} | {a.received for a in assets})
        values = [price_asset(core, a, pfr_to_gsis) for a in assets]
        if len(teams) != 2 or any(v is None for v in values) or any(t not in core.teams for t in teams):  # noqa: PLR2004
            dropped += 1
            continue
        gains, neutral = [], []
        for team in teams:
            receives = [v for a, v in zip(assets, values, strict=True) if v is not None and a.received == team]
            sends = [v for a, v in zip(assets, values, strict=True) if v is not None and a.gave == team]
            gains.append(frame_gain(team_frame(core, team), receives, sends))
            neutral.append(frame_gain(neutral_frame(core), receives, sends))
        priced.append(
            PricedTrade(draft, trade_id, (teams[0], teams[1]), (gains[0], gains[1]), (neutral[0], neutral[1]))
        )
    return priced, dropped


def _team_picks(core: Core, current: Mapping[int, str]) -> dict[str, list[PickAsset]]:
    year = core.fits.draft_year
    out: dict[str, list[PickAsset]] = defaultdict(list)
    for overall, team in current.items():
        if overall in core.slot_value:
            out[team].append(PickAsset(f"{year}:{overall}", core.slot_value[overall]))
    for team in NFLVERSE_TEAMS:
        for round_number in range(1, 8):
            _e, surplus = future_pick(core, year + 1, round_number, team)
            out[team].append(PickAsset(f"{year + 1}:{round_number}:{team}", tuple(surplus)))
    return out


def _neutral_value(core: Core, assets: Sequence[PickAsset]) -> float:
    return frame_gain(neutral_frame(core), assets, [])


def lopsided_offers(core: Core, current: Mapping[int, str], rng: random.Random, count: int) -> list[Offer]:
    """`count` offers with one side's neutral value 1.25 times the other's; the loser's own frame gain."""
    picks = _team_picks(core, current)
    teams = [t for t in NFLVERSE_TEAMS if picks.get(t)]
    offers: list[Offer] = []
    for _ in range(OFFER_TRIES):
        if len(offers) >= count:
            break
        a, b = rng.sample(teams, 2)
        give_a = rng.sample(picks[a], rng.randint(1, min(MAX_SIDE_ASSETS, len(picks[a]))))
        give_b = rng.sample(picks[b], rng.randint(1, min(MAX_SIDE_ASSETS, len(picks[b]))))
        va, vb = _neutral_value(core, give_a), _neutral_value(core, give_b)
        if min(va, vb) <= 0:
            continue
        ratio = max(va, vb) / min(va, vb)
        if abs(ratio - LOPSIDED_RATIO) > LOPSIDED_TOLERANCE:
            continue
        loser, receives, sends = (a, give_b, give_a) if va > vb else (b, give_a, give_b)
        offers.append(Offer(core.fits.draft_year, loser, frame_gain(team_frame(core, loser), receives, sends)))
    return offers


@dataclass(frozen=True)
class TradeGateResult:
    m0: float
    m0_found: bool
    real_rate: float
    lopsided_rate: float
    real_passed: bool
    lopsided_passed: bool
    per_draft: list[dict[str, Any]]
    overpayments: Mapping[str, list[float]]


def _overpayments(trades: Sequence[PricedTrade], before: int) -> dict[str, list[float]]:
    out: dict[str, list[float]] = defaultdict(list)
    for trade in trades:
        if trade.draft < before:
            for team, neutral in zip(trade.teams, trade.neutral, strict=True):
                out[team].append(-neutral)
    return out


def _margin_of(m0: float, trades: Sequence[PricedTrade], draft: int) -> Callable[[str], float]:
    table = margins(m0, _overpayments(trades, draft), NFLVERSE_TEAMS)
    return lambda team: table[team]


def _lopsided_rate(m0: float, gates: Sequence[DraftGate], trades: Sequence[PricedTrade]) -> float:
    declined = total = 0
    for gate in gates:
        margin = _margin_of(m0, trades, gate.draft)
        declined += sum(offer.gain <= margin(offer.loser) for offer in gate.offers)
        total += len(gate.offers)
    return declined / total if total else 0.0


def _real_rate(m0: float, gates: Sequence[DraftGate], trades: Sequence[PricedTrade]) -> float:
    accepted = total = 0
    for gate in gates:
        margin = _margin_of(m0, trades, gate.draft)
        for trade in gate.trades:
            total += 1
            accepted += all(g > margin(t) for t, g in zip(trade.teams, trade.gains, strict=True))
    return accepted / total if total else 0.0


def judge(gates: Sequence[DraftGate]) -> TradeGateResult:
    trades = [t for g in gates for t in g.trades]
    even = [g for g in gates if g.draft % 2 == 0]
    chosen = next((m for m in M0_GRID if _lopsided_rate(m, even, trades) >= LOPSIDED_DECLINE_RATE), None)
    m0 = chosen if chosen is not None else M0_GRID[-1]
    per_draft = [
        {"draft": g.draft, "trades": len(g.trades), "dropped": g.dropped, "both_accept": _real_rate(m0, [g], trades),
         "offers": len(g.offers), "lopsided_declined": _lopsided_rate(m0, [g], trades)}
        for g in gates
    ]  # fmt: skip
    real, lopsided = _real_rate(m0, gates, trades), _lopsided_rate(m0, gates, trades)
    return TradeGateResult(
        m0, chosen is not None, real, lopsided, real >= REAL_ACCEPT_RATE, lopsided >= LOPSIDED_DECLINE_RATE,
        per_draft, _overpayments(trades, max(GATE_DRAFTS) + 1),
    )  # fmt: skip


def window(draft: int) -> tuple[date, date]:
    return date(draft, *WINDOW_OPENS), date(draft, *WINDOW_CLOSES)


def gate_draft(
    inputs: PackInputs,
    window_trades: Sequence[TradeAsset],
    current: Mapping[int, str],
    live: tuple[Curve, Persistence],
    rng: random.Random,
) -> DraftGate:
    """One past draft: its pack as of April 1, its window's trades, its lopsided offers (`current`: that
    draft's picks as made, overall to club)."""
    core = build_core(inputs, fit_values(inputs, curve=live[0], persistence=live[1]), LAST_SLOT, live=False)
    priced, dropped = price_trades(core, window_trades, inputs.pfr_to_gsis)
    offers = lopsided_offers(core, current, rng, LOPSIDED_PER_DRAFT)
    return DraftGate(inputs.draft_year, priced, dropped, offers)


def pack_day(draft: int) -> datetime:
    return datetime(draft, *PACK_DAY, tzinfo=UTC)
