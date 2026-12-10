"""QB WORTH, ROUND 2: the candidates' pieces (docs/research/2026-12-10-nfl-draft-qb-worth-round2-preregistration.md).

Candidate 1 rates a QB on his EPA with the sacks' estimated EPA taken out and, apart, on his sack rate,
weighted by `w` (his share of sack rate, Part A). Both candidates project QBs from per-game `V` and the
games share, the in-progress season shrunk toward the one before. The gates record names which model a
pack reads (`qb_worth`): round 1's, or the candidate that passed.
"""

from collections.abc import Mapping
from enum import IntEnum
from types import MappingProxyType
from typing import Final

import pandas as pd

from research.draftsim.value.onfield import RATES, SHRINK_PLAYS, Rate

# League EPA per sack yard lost, every sack in the store's play-by-play 2016 to 2025 (preregistration 0).
SACK_EPA_PER_YARD: Final = -0.2703
# The QB's share of sack rate, Part A's `w` (0.597 on 2013 to 2025, rounded as preregistered).
QB_SACK_SHARE: Final = 0.60
QB: Final = "QB"


class QbWorth(IntEnum):
    """The QB model a pack reads: round 1's, or a round 2 candidate."""

    ROUND1 = 0
    FULL = 1  # Candidate 1: two-rate quality, availability, partial season
    AVAILABILITY = 2  # Candidate 2: round 1's quality, availability, partial season

    @property
    def availability(self) -> bool:
        return self is not QbWorth.ROUND1


def _epa_without_sacks(frame: pd.DataFrame) -> pd.Series:
    return frame["passing_epa"] + frame["rushing_epa"] - SACK_EPA_PER_YARD * frame["sack_yards_lost"].abs()


def _throws_and_carries(frame: pd.DataFrame) -> pd.Series:
    return frame["attempts"] + frame["carries"]


def _sacks(frame: pd.DataFrame) -> pd.Series:
    return frame["sacks_suffered"]


def _dropbacks(frame: pd.DataFrame) -> pd.Series:
    return frame["attempts"] + frame["sacks_suffered"]


def candidate1_rates(w: float) -> tuple[Rate, ...]:
    """Rate A (+, weight 1 - w) and the sack rate (-, weight w)."""
    if not 0.0 < w < 1.0:
        raise ValueError(f"the QB's share of sack rate must lie in (0, 1); got {w}.")
    return (
        Rate(_epa_without_sacks, _throws_and_carries, SHRINK_PLAYS, weight=1.0 - w),
        Rate(_sacks, _dropbacks, SHRINK_PLAYS, -1.0, weight=w),
    )


def rates_for(choice: QbWorth) -> Mapping[str, tuple[Rate, ...]]:
    """Every position's rates under `choice`: round 1's, with Candidate 1's QB rates when it is chosen."""
    if choice is not QbWorth.FULL:
        return RATES
    return MappingProxyType({**RATES, QB: candidate1_rates(QB_SACK_SHARE)})


def availability_for(choice: QbWorth) -> frozenset[str]:
    """The positions projected from per-game V and the games share under `choice`."""
    return frozenset({QB}) if choice.availability else frozenset()


def require_sack_yards(seasons: pd.DataFrame) -> None:
    """Fails when a season has sacks and no sack yards: the store predates the stat (re-read it)."""
    totals = seasons.groupby("season")[["sacks_suffered", "sack_yards_lost"]].sum()
    missing = totals[(totals["sacks_suffered"] > 0) & (totals["sack_yards_lost"] == 0)]
    if not missing.empty:
        raise ValueError(
            f"nfl_player_seasons has sacks and no sack_yards_lost in {sorted(int(s) for s in missing.index)}: "
            "re-read them with `python -m research.draftsim.value --task season-inputs --first 2013 --last <season>`."
        )
