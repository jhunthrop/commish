"""THE VETERAN QUARTERBACK PREMIUM, MEASURED AND GATED (Lane 328,
docs/research/2026-12-10-nfl-draft-qb-premium-preregistration.md).

`q*` is the median over the store's veteran quarterback trades (`qb_trades.select_trades`) of the multiplier on
veteran quarterbacks' worth that sets the receiving club's neutral balance to zero, each trade priced by a pack
rebuilt as of its date. The shipped `q` is the 80% bootstrap interval's lower end, rounded down to 0.1, never
below 1. Gate 1 is round 3's trade gate with and without `q`; a pass on it (and on gates 2 and 3, which read the
engine on a dev pack) publishes `q` in the next `draftsim/gates` record.
"""

import json
import logging
import math
import random
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Final

import numpy as np
from sqlalchemy import Connection

from research.draftsim.value.build import Core, fit_curve_from, fit_persistence_from, future_pick
from research.draftsim.value.frame import Asset, PickAsset, frame_gain
from research.draftsim.value.load import draft_selections, load_inputs, trades_between
from research.draftsim.value.onfield import onfield_values
from research.draftsim.value.qb_trades import QbTrade, TradeItem, describe, select_trades
from research.draftsim.value.results import latest_record, publish_record
from research.draftsim.value.round3 import FIT_DRAFTS, LIVE_DRAFT, TEST_DRAFTS, board_places
from research.draftsim.value.target import team_frames
from research.draftsim.value.trade_gate import (
    LOPSIDED_PER_DRAFT,
    LOPSIDED_SEED,
    DraftGate,
    GateLens,
    gate_core,
    judge,
    lopsided_offers,
    neutral_frame,
    pack_day,
    player_asset,
    price_trades,
    window,
)

LOG: Final = logging.getLogger(__name__)
BOOTSTRAP_DRAWS: Final = 10_000
BOOTSTRAP_SEED: Final = 20261210
INTERVAL: Final = (10.0, 90.0)
MIN_TRADES: Final = 6
PREMIUM_FLOOR: Final = 1.0
PREMIUM_STEP: Final = 0.1
FUTURE_DRAFTS: Final = 2


@dataclass(frozen=True)
class PricedQbTrade:
    trade: QbTrade
    balance_without: float  # A: the receiver's neutral balance with veteran quarterbacks' worth at 0
    premium_slope: float  # B: what each unit of q adds to it
    picks_given: float  # the neutral value of the picks the receiver gave

    @property
    def q(self) -> float:
        """The multiplier that sets the balance to zero (preregistration 2.3)."""
        if self.premium_slope > 0:
            return -self.balance_without / self.premium_slope
        return math.inf if self.balance_without < 0 else 0.0

    def balance(self, q: float) -> float:
        return self.balance_without + q * self.premium_slope

    def payload(self) -> dict[str, Any]:
        q = self.q
        return {**self.trade.payload(), "balance_at_q0": self.balance_without, "slope": self.premium_slope,
                "balance_at_q1": self.balance(1.0), "picks_given_neutral": self.picks_given,
                "q": q if math.isfinite(q) else "inf"}  # fmt: skip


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
    player = core.players.get(item.player_id or "")
    return player_asset(player) if player is not None else None


def price_trade(core: Core, trade: QbTrade, *, conditional: bool = True) -> PricedQbTrade | None:
    """The receiver's neutral balance as `A + q x B`; None when an asset cannot be priced."""
    items = [i for i in trade.items if conditional or not i.conditional]
    assets = [price_item(core, i) for i in items]
    if any(a is None for a in assets):
        return None
    receives = [a for i, a in zip(items, assets, strict=True) if a is not None and i.received == trade.receiver]
    sends = [a for i, a in zip(items, assets, strict=True) if a is not None and i.gave == trade.receiver]
    at_zero = frame_gain(neutral_frame(core, 0.0), receives, sends)
    at_one = frame_gain(neutral_frame(core, 1.0), receives, sends)
    picks = frame_gain(neutral_frame(core), [a for a in sends if isinstance(a, PickAsset)], [])
    return PricedQbTrade(trade, at_zero, at_one - at_zero, picks)


def has_top_pick_without_conditions(trade: QbTrade) -> bool:
    return any(
        i.is_pick and not i.conditional and i.gave == trade.receiver and i.pick_round in (1, 2) for i in trade.items
    )


@dataclass(frozen=True)
class Measurement:
    trades: int
    q_star: float
    interval: tuple[float, float]
    shipped: float


def measure(multipliers: Sequence[float], seed: int = BOOTSTRAP_SEED, draws: int = BOOTSTRAP_DRAWS) -> Measurement:
    """`q*`, its 80% bootstrap interval and the shipped `q` (preregistration 2.3)."""
    values = np.asarray(multipliers, dtype=float)
    rng = np.random.default_rng(seed)
    medians = np.median(values[rng.integers(0, len(values), size=(draws, len(values)))], axis=1)
    low = float(np.percentile(medians, INTERVAL[0], method="lower"))
    high = float(np.percentile(medians, INTERVAL[1], method="higher"))
    return Measurement(len(values), float(np.median(values)), (low, high), shipped_premium(low))


def shipped_premium(low: float) -> float:
    """The interval's lower end rounded down to 0.1, never below 1."""
    if not math.isfinite(low):
        return PREMIUM_FLOOR
    return max(PREMIUM_FLOOR, math.floor(round(low / PREMIUM_STEP, 9)) * PREMIUM_STEP)


def _finite(value: float) -> float | str:
    return value if math.isfinite(value) else "inf"


def _measurement_payload(m: Measurement) -> dict[str, Any]:
    return {"trades": m.trades, "q_star": _finite(m.q_star), "interval_80": [_finite(x) for x in m.interval],
            "shipped_q": m.shipped}  # fmt: skip


def live_lens(conn: Connection, now: datetime) -> GateLens:
    """Amendment A3: the live pack's curve and persistence for every past pack."""
    live = load_inputs(conn, LIVE_DRAFT, now)
    return GateLens(fit_curve_from(live.draft_picks, onfield_values(live.seasons), LIVE_DRAFT),
                    fit_persistence_from(live.games))  # fmt: skip


def price_all(conn: Connection, lens: GateLens) -> tuple[list[PricedQbTrade], list[PricedQbTrade], list[int]]:
    """Every selected trade priced with and without its conditional assets, and the unpriced trades' ids."""
    full: list[PricedQbTrade] = []
    plain: list[PricedQbTrade] = []
    unpriced: list[int] = []
    for trade in select_trades(conn):
        core = gate_core(load_inputs(conn, trade.trade_date.year, trade.moment), lens)
        priced = price_trade(core, trade)
        if priced is None:
            unpriced.append(trade.trade_id)
            continue
        full.append(priced)
        if has_top_pick_without_conditions(trade) and (bare := price_trade(core, trade, conditional=False)):
            plain.append(bare)
        LOG.info("trade %s %s: q_i %.3f", trade.trade_id, trade.quarterbacks, priced.q)
    return full, plain, unpriced


# --- gate 1: round 3's trade gate with and without the premium ---


def _gate_pair(
    conn: Connection, draft: int, lens: GateLens, q: float, rng: random.Random
) -> tuple[DraftGate, DraftGate]:
    inputs = load_inputs(conn, draft, pack_day(draft))
    core = gate_core(inputs, lens)
    board = board_places(conn, draft)
    trades = trades_between(conn, *window(draft))
    frames = team_frames(core, board)
    offers = lopsided_offers(core, draft_selections(conn, draft), rng, LOPSIDED_PER_DRAFT, frames)
    out: list[DraftGate] = []
    for premium, lens_frames in ((1.0, frames), (q, team_frames(core, board, q))):
        priced, dropped, premiums = price_trades(
            core, trades, inputs.pfr_to_gsis, lens_frames, neutral_frame(core, premium)
        )
        out.append(DraftGate(draft, priced, dropped, offers, premiums))
    LOG.info("gate 1 %s: %s trades priced", draft, len(out[0].trades))
    return out[0], out[1]


def trade_gate_with(conn: Connection, lens: GateLens, q: float) -> dict[str, Any]:
    rng = random.Random(LOPSIDED_SEED)
    base: list[DraftGate] = []
    with_q: list[DraftGate] = []
    for draft in (*FIT_DRAFTS, *TEST_DRAFTS):
        one, other = _gate_pair(conn, draft, lens, q, rng)
        base.append(one)
        with_q.append(other)
    fit, test = frozenset(FIT_DRAFTS), frozenset(TEST_DRAFTS)
    before, after = judge(base, fit, test), judge(with_q, fit, test)
    keep = lambda r: {k: v for k, v in asdict(r).items() if k != "overpayments"}  # noqa: E731
    return {
        "q": q,
        "without_premium": keep(before),
        "with_premium": keep(after),
        "passed": after.real_rate >= before.real_rate and after.lopsided_rate >= before.lopsided_rate,
    }


def run_qb_premium(conn: Connection, now: datetime, results_path: Path | None = None) -> dict[str, Any]:
    """Part A, then gate 1, written to `results_path`. Publishes nothing: gates 2 and 3 read the engine on a
    dev pack built with the premium, and `publish_premium` follows only when all three pass."""
    lens = live_lens(conn, now)
    full, plain, unpriced = price_all(conn, lens)
    summary: dict[str, Any] = {
        "trades": [p.payload() for p in full],
        "unpriced": unpriced,
        "costs": {str(p.trade.trade_id): [describe(i) for i in p.trade.items] for p in full},
        "gates_version": None,
    }
    if len(full) < MIN_TRADES:
        summary["status"] = "NEEDS_CONTEXT"
        _write(results_path, summary)
        return summary
    measured = measure([p.q for p in full])
    summary["measurement"] = _measurement_payload(measured)
    if plain:
        summary["sensitivity_unconditional"] = _measurement_payload(measure([p.q for p in plain]))
    summary["gate1"] = trade_gate_with(conn, lens, measured.shipped)
    _write(results_path, summary)
    return summary


def run_anchored_gate(conn: Connection, now: datetime, q: float, results_path: Path | None = None) -> dict[str, Any]:
    """Amendment A1: gate 1 at the elite-quarterback anchor's `q` (solved on the engine), written to
    `results_path`. Publishes nothing."""
    summary = {"amendment": "A1", "gate1": trade_gate_with(conn, live_lens(conn, now), q)}
    _write(results_path, summary)
    return summary


def publish_premium(conn: Connection, now: datetime, results_path: Path) -> int:
    """The next `draftsim/gates` record with the `q` gate 1 passed at in a results file (the other gates are
    judged on the engine before this runs)."""
    summary = json.loads(results_path.read_text())
    gate = summary.get("gate1", {})
    if not gate.get("passed"):
        raise ValueError(f"{results_path} records no passed gate 1; nothing is published.")
    q = float(gate["q"])
    previous = latest_record(conn)
    if previous is None:
        raise ValueError("no draftsim/gates record to carry the premium forward.")
    record = replace(previous, qb_veteran_premium=q)
    return publish_record(
        conn, record, now, f"lane 328 veteran quarterback premium {q}, preregistration 2026-12-10 amendment A1"
    )


def _write(path: Path | None, summary: dict[str, Any]) -> None:
    if path is not None:
        path.write_text(json.dumps(summary, indent=2, sort_keys=True, default=float) + "\n")
