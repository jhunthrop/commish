"""FUTURE PICKS (preregistration 1.6): an expected slot from the original team's projected strength,
regressed toward the middle by `rho^k`, spread normally with sd `residual x sqrt(k)`, valued as the
expectation of the slot's surplus over that spread, shifted `k` seasons."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd

TEAMS_PER_ROUND: Final = 32
MIDDLE_SLOT: Final = (TEAMS_PER_ROUND + 1) / 2
# The least spread a slot is given: a current-year pick with no number still lands on whole slots.
MIN_SPREAD: Final = 1.0


@dataclass(frozen=True)
class Persistence:
    """Year-to-year correlation of team win percentage and the residual sd of the slot regression."""

    rho: float
    residual_slots: float
    seasons: tuple[int, ...]


def win_percentages(games: pd.DataFrame) -> pd.DataFrame:
    """`season`, `team`, `pct` from games with `home_team`, `away_team`, `home_score`, `away_score`."""
    played = games.dropna(subset=["home_score", "away_score"])
    rows = []
    for game in played.to_dict("records"):
        home, away = float(game["home_score"]), float(game["away_score"])
        result = 0.5 if home == away else float(home > away)
        rows.append({"season": int(game["season"]), "team": game["home_team"], "win": result})
        rows.append({"season": int(game["season"]), "team": game["away_team"], "win": 1.0 - result})
    frame = pd.DataFrame(rows)
    grouped: pd.DataFrame = frame.groupby(["season", "team"], as_index=False).agg(pct=("win", "mean"))
    return grouped


def fit_persistence(pcts: pd.DataFrame) -> Persistence:
    """rho from consecutive seasons; the residual in slots from regressing next season's rank on this one's."""
    merged = pcts.merge(pcts.assign(season=pcts["season"] - 1), on=["season", "team"], suffixes=("", "_next"))
    if len(merged) < TEAMS_PER_ROUND:
        raise ValueError("fewer than one season pair of team records; future picks cannot be spread.")
    rho = float(np.corrcoef(merged["pct"], merged["pct_next"])[0, 1])
    ranks = pcts.assign(rank=pcts.groupby("season")["pct"].rank(method="average"))
    paired = ranks.merge(ranks.assign(season=ranks["season"] - 1), on=["season", "team"], suffixes=("", "_next"))
    predicted = MIDDLE_SLOT + rho * (paired["rank"] - MIDDLE_SLOT)
    residual = float(np.sqrt(np.mean((paired["rank_next"] - predicted) ** 2)))
    return Persistence(rho, residual, tuple(sorted(pcts["season"].unique().tolist())))


def expected_slot(strength_slot: float, k: int, persistence: Persistence) -> float:
    return MIDDLE_SLOT + persistence.rho**k * (strength_slot - MIDDLE_SLOT)


def slot_weights(center: float, k: int, persistence: Persistence) -> list[float]:
    """Normal weights over slots 1..32 within the round, renormalised."""
    sd = max(MIN_SPREAD, persistence.residual_slots * math.sqrt(k))
    raw = [math.exp(-0.5 * ((slot - center) / sd) ** 2) for slot in range(1, TEAMS_PER_ROUND + 1)]
    total = sum(raw)
    return [w / total for w in raw]


def future_pick_surplus(  # noqa: PLR0913, PLR0917 - the pick and the fits it reads
    round_number: int,
    k: int,
    strength_slot: float,
    persistence: Persistence,
    slot_value: Mapping[int, Sequence[float]],
    horizon: int,
) -> tuple[float, list[float]]:
    """The expected overall pick and its surplus by season, aligned to the horizon (0 before its draft)."""
    center = expected_slot(strength_slot, k, persistence)
    weights = slot_weights(center, k, persistence)
    base = (round_number - 1) * TEAMS_PER_ROUND
    last = max(slot_value)
    expected = np.zeros(horizon)
    for slot, weight in enumerate(weights, start=1):
        values = slot_value[min(base + slot, last)]
        for season in range(k, horizon):
            expected[season] += weight * values[season - k]
    overall = base + sum(w * s for s, w in enumerate(weights, start=1))
    return round(overall, 2), [round(float(x), 3) for x in expected]


def strength_slots(roster_worth: Mapping[str, float]) -> dict[str, float]:
    """Weakest projected roster picks first: slot 1 is the lowest summed worth."""
    ordered = sorted(roster_worth, key=lambda team: (roster_worth[team], team))
    return {team: float(place) for place, team in enumerate(ordered, start=1)}
