"""PROSPECTS, SLOTS AND THE ROOKIE SCALE (preregistration 1.6).

The realised value curve: per position and season from the draft `k` (1..5), `V = c0 + c1 x log(slot)`
over drafted players' own `V` (0 when they took no snap). A prospect's worth is the dollar line of
that curve at his board rank. A slot's value is the position mix around it times the curve's worth,
less the rookie scale's cap numbers, four seasons, then nothing.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import pandas as pd

from research.draftsim.value.money import POINT, DollarLine
from research.draftsim.value.teams_codes import POSITION_GROUPS, POSITIONS, pack_position

CURVE_SEASONS: Final = 5
MIN_PICKS: Final = 40
MIX_WINDOW: Final = 16
ROOKIE_DEAL_SEASONS: Final = 4
# Equal steps over four seasons sum to 4 x y1 + 6 x step.
_STEP_WEIGHT: Final = 6.0


@dataclass(frozen=True)
class Curve:
    """Per position, per season from the draft: intercept and slope on log(slot)."""

    coefficients: Mapping[str, tuple[tuple[float, float], ...]]
    picks: Mapping[str, int]

    def value(self, position: str, slot: float, k: int) -> float:
        c0, c1 = self.coefficients[position][k]
        return max(0.0, c0 + c1 * math.log(max(1.0, slot)))

    def payload(self) -> dict[str, Any]:
        return {"coefficients": {p: [list(c) for c in cs] for p, cs in self.coefficients.items()},
                "picks": dict(self.picks)}  # fmt: skip


def drafted_outcomes(draft_picks: pd.DataFrame, values: pd.DataFrame, drafts: Sequence[int]) -> pd.DataFrame:
    """One row per drafted player of `drafts` and season `k` from his draft: slot, position, realised V."""
    by_key = values.set_index(["player_id", "season"])["V"].to_dict()
    rows: list[dict[str, Any]] = []
    for pick in draft_picks[draft_picks["season"].isin(drafts)].to_dict("records"):
        position = pack_position(str(pick["position"]))
        if position is None:
            continue
        for k in range(CURVE_SEASONS):
            rows.append({"pos": position, "slot": int(pick["pick"]), "k": k,
                         "V": float(by_key.get((pick["player_id"], int(pick["season"]) + k), 0.0))})  # fmt: skip
    return pd.DataFrame(rows)


def _fit(group: pd.DataFrame) -> tuple[tuple[float, float], ...]:
    out = []
    for k in range(CURVE_SEASONS):
        season = group[group["k"] == k]
        slope, intercept = np.polyfit(np.log(season["slot"].to_numpy(float)), season["V"].to_numpy(float), 1)
        out.append((float(intercept), float(slope)))
    return tuple(out)


def fit_curve(outcomes: pd.DataFrame) -> Curve:
    picks = {pos: int((outcomes[(outcomes["pos"] == pos) & (outcomes["k"] == 0)]).shape[0]) for pos in POSITIONS}
    coefficients: dict[str, tuple[tuple[float, float], ...]] = {}
    for pos in POSITIONS:
        members = (pos,) if picks[pos] >= MIN_PICKS else POSITION_GROUPS[pos]
        group = outcomes[outcomes["pos"].isin(members)]
        if group.empty:
            raise ValueError(f"no drafted player at {pos} or its group in the curve's window.")
        coefficients[pos] = _fit(group)
    return Curve(coefficients, picks)


def position_mix(draft_picks: pd.DataFrame, last_slot: int) -> dict[int, dict[str, float]]:
    """The share of each position among picks within `MIX_WINDOW` slots of each slot."""
    positions = draft_picks.assign(pos=draft_picks["position"].map(lambda p: pack_position(str(p)))).dropna(
        subset=["pos"]
    )
    mix: dict[int, dict[str, float]] = {}
    for slot in range(1, last_slot + 1):
        near = positions[(positions["pick"] - slot).abs() <= MIX_WINDOW]
        counts = near["pos"].value_counts(normalize=True)
        mix[slot] = {str(pos): float(share) for pos, share in counts.items()}
    return mix


def rookie_cap_by_season(four_year_total: float, year_one: float, horizon: int) -> list[float]:
    """Year one as given, years two to four rising by the equal step that makes the four sum to the
    total, then nothing (preregistration 1.6)."""
    step = (four_year_total - ROOKIE_DEAL_SEASONS * year_one) / _STEP_WEIGHT
    lines = [year_one + k * step for k in range(ROOKIE_DEAL_SEASONS)]
    return [round(lines[k]) if k < ROOKIE_DEAL_SEASONS else 0 for k in range(horizon)]


def prospect_worth(
    curve: Curve, lines: Mapping[str, DollarLine], position: str, rank: float, caps: Sequence[float]
) -> list[float]:
    """Expected on-field worth by season, his board rank standing in for the slot."""
    return [
        lines[position].share(curve.value(position, rank, k)) * caps[k] / POINT if k < CURVE_SEASONS else 0.0
        for k in range(len(caps))
    ]


def slot_surplus(  # noqa: PLR0913, PLR0917 - the slot's inputs, each a separate fit
    slot: int,
    curve: Curve,
    lines: Mapping[str, DollarLine],
    mix: Mapping[str, float],
    rookie_caps: Sequence[float],
    caps: Sequence[float],
) -> list[float]:
    """Expected surplus of a pick at `slot` by season: worth over the mix less the rookie cap numbers,
    zero after the rookie deal."""
    out: list[float] = []
    for k, cap in enumerate(caps):
        if k >= ROOKIE_DEAL_SEASONS:
            out.append(0.0)
            continue
        worth = sum(share * lines[pos].share(curve.value(pos, slot, k)) * cap / POINT for pos, share in mix.items())
        out.append(round(worth - rookie_caps[k] / POINT, 3))
    return out
