"""DEPTH BY SNAP SHARE (Lane 318, re-sign preregistration section 10).

For each position, the slots a club fields there: its starters, then three backups. Each slot's share is its
mean share of the position's phase over every club-season in the window, the club's players at the position
ordered by that share (an empty slot counts 0). A slot's weight in `needs` is its share over the first
starter's; a starter within ten points of the first keeps weight 1. Phases follow the value model: offense
or defense snaps, special teams snaps for long snappers, games for kickers and punters.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Final

import pandas as pd

from research.draftsim.value.onfield import PHASE_OF
from research.draftsim.value.teams_codes import POSITIONS, STARTERS, pack_position

DEPTH_BACKUPS: Final = 3
DEPTH_WINDOW: Final = 5
# The window ends two seasons before the draft: the season just before it is still being played.
DEPTH_LAG: Final = 2
STARTER_BAND: Final = 0.10

_AMOUNT: Final = {"offense": "offense_snaps", "defense": "defense_snaps", "st": "st_snaps", "games": "games"}
_TEAM_TOTAL: Final = {"offense": "team_offense_snaps", "defense": "team_defense_snaps", "st": "team_st_snaps"}


@dataclass(frozen=True)
class DepthTable:
    seasons: tuple[int, ...]
    shares: Mapping[str, tuple[float, ...]]
    weights: Mapping[str, tuple[float, ...]]

    def payload(self) -> dict[str, Any]:
        return {"seasons": list(self.seasons),
                "shares": {pos: [round(x, 4) for x in v] for pos, v in self.shares.items()},
                "weights": {pos: [round(x, 4) for x in v] for pos, v in self.weights.items()}}  # fmt: skip


def depth_seasons(draft_year: int) -> range:
    last = draft_year - DEPTH_LAG
    return range(last - DEPTH_WINDOW + 1, last + 1)


def club_shares(frame: pd.DataFrame) -> pd.Series:
    """Each row's share of its club's own phase total (games: the club's most games by anyone), the depth order."""
    phase = frame["pos"].map(PHASE_OF)
    amount = pd.Series(0.0, index=frame.index)
    total = pd.Series(0.0, index=frame.index)
    most_games = frame.groupby(["season", "team"])["games"].transform("max").astype(float)
    for name, column in _AMOUNT.items():
        chosen = phase == name
        amount = amount.where(~chosen, frame[column].astype(float))
        denominator = most_games if name == "games" else frame[_TEAM_TOTAL[name]].astype(float)
        total = total.where(~chosen, denominator)
    return (amount / total.where(total > 0)).fillna(0.0).clip(0.0, 1.0)


def _weights(shares: tuple[float, ...], starters: int) -> tuple[float, ...]:
    top = shares[0]
    if top <= 0:
        return (1.0,) * starters + (0.0,) * (len(shares) - starters)
    out = []
    for slot, share in enumerate(shares):
        near_top = slot < starters and top - share <= STARTER_BAND
        out.append(1.0 if near_top else min(1.0, share / top))
    return tuple(out)


def fit_depth(seasons: pd.DataFrame, years: Iterable[int]) -> DepthTable:
    """The table from raw player seasons (`load_player_seasons`) over `years`."""
    window = tuple(sorted(set(years)))
    frame = seasons[seasons["season"].isin(window)]
    if frame.empty:
        raise ValueError(f"no player seasons in {window}; the depth table needs the season inputs.")
    frame = frame.assign(pos=frame["position"].map(pack_position)).dropna(subset=["pos"])
    frame = frame.assign(share=club_shares(frame))
    club_seasons = frame[["season", "team"]].drop_duplicates()
    shares: dict[str, tuple[float, ...]] = {}
    weights: dict[str, tuple[float, ...]] = {}
    for pos in POSITIONS:
        slots = STARTERS[pos] + DEPTH_BACKUPS
        ranked = frame[frame["pos"] == pos].sort_values("share", ascending=False)
        by_club = {key: list(group["share"])[:slots] for key, group in ranked.groupby(["season", "team"])}
        sums = [0.0] * slots
        for key in club_seasons.itertuples(index=False):
            for slot, share in enumerate(by_club.get((key.season, key.team), [])):
                sums[slot] += float(share)
        shares[pos] = tuple(total / len(club_seasons) for total in sums)
        weights[pos] = _weights(shares[pos], STARTERS[pos])
    return DepthTable(window, shares, weights)
