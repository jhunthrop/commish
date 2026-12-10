"""THE CAP AND VALUE TO DOLLARS (preregistration 1.1 and 1.5).

The league cap by season, projected past the last known season at the median growth of the ten known
seasons before it (2021's cut and 2022's rebound left out). The dollar line per position:
`share_of_cap = a + b x V_hat` over recent veteran contracts, slope at 0 or more, floored at the
position's 10th percentile share; a thin position takes its group's line and keeps its own floor.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import median
from types import MappingProxyType
from typing import Any, Final

import numpy as np

from research.draftsim.value.teams_codes import POSITION_GROUPS, POSITIONS

GROWTH_WINDOW: Final = 10
GROWTH_EXCLUDED: Final = frozenset({2021, 2022})
MIN_CONTRACTS: Final = 15
FLOOR_QUANTILE: Final = 0.10
POINT: Final = 1_000_000.0
# The share of a draft-year season's cap that free agency can still turn into wins after April 1: the 2016 to 2025
# veteran signings dated April 1 to September 30 (ESPN's transactions) over the clubs' April 1 cap space. Fit by
# Lane 331 (`lane-331-wins-worth`, its preregistration 2.5 and results doc), reused as a constant by Lane 332.
FREE_AGENCY_SHARE: Final = 0.1085
# p[pos], the position premium the upgrade rule multiplies worth by (Lane 332, its preregistration section 3):
# measured on the 2016 to 2025 veteran trades that cost a first- or second-round pick, each the multiplier that
# zeroes the receiving club's neutral balance, the median per position shrunk toward 1 by n / (n + 5), 1 under 3
# trades. Fit by `python -m research.draftsim.value --task position-premium`; a position absent reads 1.
POSITION_PREMIUM: Final[Mapping[str, float]] = MappingProxyType(
    {"QB": 2.4006, "OT": 1.6502, "IDL": 1.1106, "EDGE": 1.0347, "WR": 0.7834}
)
_LINE_POINTS: Final = 2


def project_caps(known: Mapping[int, float], seasons: Sequence[int]) -> tuple[dict[int, float], float]:
    """The cap of every season asked for (known ones as known) and the growth used past the last."""
    if not known:
        raise ValueError("no league cap is known; the cap history (nfl_cap_league) is empty.")
    last = max(known)
    growth_years = [
        year for year in range(last - GROWTH_WINDOW + 1, last + 1)
        if year in known and year - 1 in known and year not in GROWTH_EXCLUDED
    ]  # fmt: skip
    growth = median(known[year] / known[year - 1] for year in growth_years) if growth_years else 1.0
    caps = {season: known.get(season, known[last] * growth ** max(0, season - last)) for season in seasons}
    return caps, growth


@dataclass(frozen=True)
class DollarLine:
    position: str
    a: float
    b: float
    floor: float
    n: int
    pooled: bool

    def share(self, v_hat: float) -> float:
        return max(self.floor, self.a + self.b * v_hat)

    def payload(self) -> dict[str, Any]:
        return {"position": self.position, "a": self.a, "b": self.b, "floor": self.floor, "n": self.n,
                "pooled": self.pooled}  # fmt: skip

    @staticmethod
    def from_payload(payload: Mapping[str, Any]) -> "DollarLine":
        return DollarLine(str(payload["position"]), float(payload["a"]), float(payload["b"]),
                          float(payload["floor"]), int(payload["n"]), bool(payload["pooled"]))  # fmt: skip


@dataclass(frozen=True)
class PricedContract:
    """One veteran contract as the line sees it: position, the value it bought, its share of the cap."""

    position: str
    x: float
    share: float


def _line(points: Sequence[PricedContract]) -> tuple[float, float]:
    x = np.array([p.x for p in points])
    y = np.array([p.share for p in points])
    if len(points) < _LINE_POINTS or float(np.var(x)) == 0.0:
        return float(y.mean()) if len(y) else 0.0, 0.0
    slope, intercept = np.polyfit(x, y, 1)
    if slope < 0:
        return float(y.mean()), 0.0
    return float(intercept), float(slope)


def fit_dollar_lines(contracts: Sequence[PricedContract]) -> dict[str, DollarLine]:
    by_position: dict[str, list[PricedContract]] = {pos: [] for pos in POSITIONS}
    for contract in contracts:
        if contract.position in by_position:
            by_position[contract.position].append(contract)
    lines: dict[str, DollarLine] = {}
    for pos in POSITIONS:
        own = by_position[pos]
        pooled = len(own) < MIN_CONTRACTS
        sample = [c for group_pos in POSITION_GROUPS[pos] for c in by_position[group_pos]] if pooled else own
        if not sample:
            raise ValueError(f"no veteran contract prices {pos} or its group; the contract window is empty.")
        a, b = _line(sample)
        shares = [c.share for c in (own or sample)]
        floor = float(np.quantile(shares, FLOOR_QUANTILE))
        lines[pos] = DollarLine(pos, a, b, floor, len(sample), pooled)
    return lines


def worth_points(line: DollarLine, v_hat: float, cap: float) -> float:
    """A season's worth in points (that season's cap dollars over a million)."""
    return line.share(v_hat) * cap / POINT
