"""SELLERS THAT SELL (Lane 333, docs/research/2026-12-10-nfl-draft-qb-prices-preregistration.md sections 3, 4 and 6).

`p[QB]` is fit to the founder's prices on the engine (Go, `TestQBPremiumFit`) and handed in. This run then fits the
seller rule by grid search on the senders of Lane 332's priced veteran trades, each read in a pack as of its date
with the sender's window from that pack and its margin from gate 1's rule run with the seller rule off, and reads
gates 1 and 2 under the terms it would ship. Publishes nothing: `--task trade-terms` publishes the terms.
"""

import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from sqlalchemy import Connection

from research.draftsim.value.frame import frame_gain
from research.draftsim.value.qb_trades import QB, VeteranTrade, select_trades
from research.draftsim.value.trade_gate import GateLens
from research.draftsim.value.trade_terms import SellerRule, TradeTerms, TradeTermsError, latest_terms
from research.draftsim.value.upgrade import REBUILD, upgrade_frames
from research.draftsim.value.upgrade_gate import (
    RULE,
    SENDERS_NEEDED,
    CoreCache,
    MarginOf,
    before_trade,
    board_for,
    live_lens,
    price_item,
    run_gate1,
    run_gate2,
    sides_of,
    trade_core,
)

LOG: Final = logging.getLogger(__name__)
DISCOUNTS: Final = tuple(round(0.30 + 0.05 * k, 2) for k in range(15))  # 0.30 to 1.00
AGES: Final = tuple(range(26, 32))  # 26 to 31


@dataclass(frozen=True)
class SenderRead:
    """One priced trade's sender: its window, margin, and its gain at each grid point (`by_point`, keyed
    `(discount, age)`)."""

    trade: VeteranTrade
    window: str
    margin: float
    by_point: dict[tuple[float, int], float]

    @property
    def is_qb(self) -> bool:
        return QB in self.trade.positions

    def accepts(self, point: tuple[float, int]) -> bool:
        return self.by_point[point] > self.margin


def grid_points() -> list[tuple[float, int]]:
    return [(d, a) for d in DISCOUNTS for a in AGES]


def read_sender(  # noqa: PLR0913, PLR0917 - the trade, its pack's reads and the margin
    conn: Connection, trade: VeteranTrade, lens: GateLens, terms: TradeTerms, margin_of: MarginOf, cores: CoreCache
) -> SenderRead | None:
    """The sender's gain at every grid point; None when an asset cannot be priced."""
    core = trade_core(conn, trade, lens, cores)
    assets = [price_item(core, i) for i in trade.items]
    if any(a is None for a in assets):
        return None
    frames, _neutral = upgrade_frames(core, board_for(conn, trade), terms)
    receives, sends = sides_of(trade, assets, trade.sender)
    frame = before_trade(frames[trade.sender], receives)
    window = core.teams[trade.sender].window
    off = frame_gain(frame, receives, sends)
    by_point: dict[tuple[float, int], float] = {}
    for point in grid_points():
        if window != REBUILD or frame.club is None:
            by_point[point] = off
            continue
        club = replace(frame.club, seller=SellerRule(point[0], float(point[1])))
        by_point[point] = frame_gain(replace(frame, club=club), receives, sends)
    return SenderRead(trade, window, margin_of(trade.trade_date.year, trade.sender), by_point)


def grid_table(reads: Sequence[SenderRead]) -> list[dict[str, Any]]:
    return [
        {"rebuild_discount": d, "rebuild_age": a, "qb_senders": sum(r.accepts((d, a)) for r in reads if r.is_qb),
         "senders": sum(r.accepts((d, a)) for r in reads)}
        for d, a in grid_points()
    ]  # fmt: skip


def choose(grid: Sequence[dict[str, Any]]) -> SellerRule | None:
    """Section 4: the most senders among points with at least 5 of 7 QB senders, ties to the discount nearest 1,
    then the higher age; None when no point reaches 5 of 7."""
    eligible = [row for row in grid if row["qb_senders"] >= SENDERS_NEEDED]
    if not eligible:
        return None
    best = max(eligible, key=lambda r: (r["senders"], r["rebuild_discount"], r["rebuild_age"]))
    return SellerRule(best["rebuild_discount"], float(best["rebuild_age"]))


def fit_terms(base: TradeTerms, qb_premium: float) -> TradeTerms:
    """The terms the fit runs under: the base's, `p[QB]` from the founder's prices, no seller rule."""
    provenance = {**base.provenance, "QB": f"lane 333 founder's prices fit, p {qb_premium}"}
    return TradeTerms({**base.position_premium, QB: qb_premium}, base.free_agency_share, None, provenance)


def run_qb_prices(conn: Connection, now: datetime, results_path: Path | None, qb_premium: float) -> dict[str, Any]:
    """Section 4's grid, then gates 1 and 2 under the terms it would ship, written to `results_path`."""
    base = latest_terms(conn)
    if base is None:
        raise TradeTermsError("no trade terms (draftsim/trade-terms) are published: publish Lane 332's first.")
    terms = fit_terms(base, qb_premium)
    lens = live_lens(conn, now)
    off = run_gate1(conn, lens, terms)
    LOG.info("gate 1 with the seller rule off: %s", off.summary["passed"])
    trades = select_trades(conn)
    cores: CoreCache = {}
    reads = [r for t in trades if (r := read_sender(conn, t, lens, terms, off.margin_of[RULE], cores)) is not None]
    grid = grid_table(reads)
    chosen = choose(grid)
    LOG.info("seller rule: %s", chosen)
    shipped = replace(terms, seller=chosen)
    one = run_gate1(conn, lens, shipped) if chosen is not None else off
    summary: dict[str, Any] = {
        "terms": shipped.payload(),
        "seller": {
            "grid": grid, "chosen": chosen.payload() if chosen else None, "priced": len(reads),
            "qb_priced": sum(r.is_qb for r in reads),
            "senders": [{**r.trade.payload(), "window": r.window, "margin": r.margin,
                         "gain_off": r.by_point[(1.0, AGES[-1])]} for r in reads],
        },
        "gate1_seller_off": off.summary,
        "gate1": one.summary,
        "gate2": run_gate2(conn, trades, lens, shipped, one.margin_of, cores),
    }  # fmt: skip
    if results_path is not None:
        results_path.write_text(json.dumps(summary, indent=2, sort_keys=True, default=float) + "\n")
    return summary
