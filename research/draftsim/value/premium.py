"""THE POSITION PREMIUM `p[pos]` (Lane 332, docs/research/2026-12-10-nfl-draft-contract-worth-preregistration.md
section 3).

Every veteran trade of 2016 to 2025 that cost the receiving club a first- or second-round pick, priced in a pack
as of its date. Per trade, `p_i` is the first value on a 0.001 grid in [0, 10] at which the receiving club's
neutral balance (the median club's gain from what it received less what it sent, under the upgrade rule with
the trade's position at `p_i` and every other at 1) reaches 0. Per position the median, shrunk toward 1 by
`n / (n + 5)`, 1 under three trades. Writes the table and every trade; the shipped table is
`money.POSITION_PREMIUM`, copied from it.
"""

import json
import logging
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from statistics import median
from typing import Any, Final

from sqlalchemy import Connection

from research.draftsim.value.build import Core
from research.draftsim.value.frame import Asset, Club, Frame, PickAsset, frame_gain
from research.draftsim.value.load import load_inputs
from research.draftsim.value.money import FREE_AGENCY_SHARE
from research.draftsim.value.qb_trades import VeteranTrade, select_trades
from research.draftsim.value.teams_codes import POSITIONS
from research.draftsim.value.trade_gate import GateLens, gate_core
from research.draftsim.value.upgrade import club_holdings, median_club
from research.draftsim.value.upgrade_gate import live_lens, mean_next_first, price_item

LOG: Final = logging.getLogger(__name__)
GRID_STEP: Final = 0.001
PREMIUM_MAX: Final = 10.0
MIN_TRADES: Final = 3
SHRINK_TRADES: Final = 5.0
PREMIUM_DIGITS: Final = 4

Balance = Callable[[float], float]


def neutral_median_club(core: Core) -> Mapping[str, Mapping[str, tuple[float, ...]]]:
    """The neutral frame's club: league-median starters at trade worth (rule 2.4)."""
    return median_club(club_holdings(core), len(core.neutral_weights))


def neutral_balance(
    core: Core, position: str, receives: Sequence[Asset], sends: Sequence[Asset], free_agency_share: float
) -> Balance:
    """`B(p)`: the receiving club's neutral gain with `position` at premium `p`, every other at 1."""
    holdings = neutral_median_club(core)

    def balance(premium: float) -> float:
        club = Club(holdings, {position: premium}, free_agency_share)
        return frame_gain(Frame(core.neutral_weights, {}, club=club), receives, sends)

    return balance


def solve_premium(balance: Balance) -> float:
    """Section 3.4: 0 when `B(0) >= 0`, else the first grid value where `B >= 0`, else the clip's top."""
    if balance(0.0) >= 0:
        return 0.0
    steps = round(PREMIUM_MAX / GRID_STEP)
    for k in range(1, steps + 1):
        premium = k * GRID_STEP
        if balance(premium) >= 0:
            return round(premium, 3)
    return PREMIUM_MAX


def shrunk_premium(values: Sequence[float]) -> float:
    """Section 3.5: `1 + (median - 1) x n / (n + 5)`, 1 under three trades."""
    n = len(values)
    if n < MIN_TRADES:
        return 1.0
    return round(1.0 + (median(values) - 1.0) * n / (n + SHRINK_TRADES), PREMIUM_DIGITS)


@dataclass(frozen=True)
class PricedTrade:
    trade: VeteranTrade
    priced: bool
    b0: float | None = None
    b1: float | None = None
    premium: float | None = None
    picks_given_firsts: float | None = None

    def payload(self) -> dict[str, Any]:
        out = {**self.trade.payload(), "priced": self.priced}
        if not self.priced:
            return out
        return {**out, "b0": round(self.b0 or 0.0, 3), "b1": round(self.b1 or 0.0, 3), "p": self.premium,
                "picks_given_firsts": self.picks_given_firsts}  # fmt: skip


def price_trade(core: Core, trade: VeteranTrade, free_agency_share: float = FREE_AGENCY_SHARE) -> PricedTrade:
    """One trade's `p_i` in its pack."""
    assets = [price_item(core, item) for item in trade.items]
    if any(a is None for a in assets):
        return PricedTrade(trade, priced=False)
    pairs = [(item, a) for item, a in zip(trade.items, assets, strict=True) if a is not None]
    receives = [a for item, a in pairs if item.received == trade.receiver]
    sends = [a for item, a in pairs if item.gave == trade.receiver]
    balance = neutral_balance(core, trade.position, receives, sends, free_agency_share)
    picks = [a for a in sends if isinstance(a, PickAsset)]
    neutral = Frame(core.neutral_weights, {}, club=Club(neutral_median_club(core)))
    firsts = frame_gain(neutral, picks, []) / mean_next_first(core, neutral)
    return PricedTrade(trade, True, balance(0.0), balance(1.0), solve_premium(balance), round(firsts, 3))


def premium_table(priced: Sequence[PricedTrade]) -> dict[str, dict[str, Any]]:
    """Per position: the priced trades' count, their median `p_i` and the shrunk `p`."""
    by_position: dict[str, list[float]] = defaultdict(list)
    for row in priced:
        if row.priced and row.premium is not None:
            by_position[row.trade.position].append(row.premium)
    return {
        pos: {"n": len(by_position[pos]), "median": median(by_position[pos]) if by_position[pos] else None,
              "p": shrunk_premium(by_position[pos])}
        for pos in POSITIONS
    }  # fmt: skip


def price_all(conn: Connection, trades: Sequence[VeteranTrade], lens: GateLens) -> list[PricedTrade]:
    """Every trade in a pack as of its date, one pack per date."""
    cores: dict[date, Core] = {}
    out: list[PricedTrade] = []
    for trade in trades:
        if trade.trade_date not in cores:
            cores[trade.trade_date] = gate_core(load_inputs(conn, trade.trade_date.year, trade.moment), lens)
        row = price_trade(cores[trade.trade_date], trade)
        LOG.info("%s %s %s: p %s", trade.trade_date, trade.receiver, trade.position, row.premium)
        out.append(row)
    return out


def run_premium(conn: Connection, now: datetime, results_path: Path | None) -> dict[str, Any]:
    """Section 3 on the store, written to `results_path`."""
    priced = price_all(conn, select_trades(conn), live_lens(conn, now))
    summary = {"table": premium_table(priced), "trades": [row.payload() for row in priced]}
    if results_path is not None:
        results_path.write_text(json.dumps(summary, indent=2, sort_keys=True, default=float) + "\n")
    return summary
