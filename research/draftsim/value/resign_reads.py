"""A PLAYER'S SEASON AS THE RE-SIGN MODELS READ IT (Lane 320, round 2 preregistration 2.1, 2.2, 2.6; Lane 321,
round 3 preregistration 2).

`SeasonReads.of` takes the value model's player seasons (`onfield_values`) and answers, for a player and a
season: his snap share then and the season before and the larger of the two, whether his depth slot at his club
(Lane 318's order by the club's own phase total) was inside the position's starters in either of those two
seasons, and his worth's rank at his position league-wide over `32 x starters`. A season he has no row in reads
0, not a starter, and one past the last. Round 4 (Lane 326) adds his worth over the median worth of the league's
`32 x starters` best at his season position that season (0 with no row).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd

from research.draftsim.value.depth import club_shares
from research.draftsim.value.teams_codes import STARTERS

LEAGUE_CLUBS: Final = 32


def starters_median(pool: np.ndarray, position: str) -> float:
    """The median `V` of the `32 x starters` best in `pool` (all of it when it is shorter)."""
    best = np.sort(np.asarray(pool, dtype=float))[::-1][: LEAGUE_CLUBS * STARTERS[position]]
    return float(np.median(best)) if len(best) else 0.0


def scaled_rank(v: float, pool: np.ndarray, position: str) -> float:
    """`v`'s rank in `pool` (1 plus the count strictly above it) over `32 x starters` at `position`."""
    ordered = np.sort(np.asarray(pool, dtype=float))
    better = len(ordered) - int(np.searchsorted(ordered, v, side="right"))
    return (1 + better) / (LEAGUE_CLUBS * STARTERS[position])


@dataclass(frozen=True)
class SeasonRead:
    share: float
    share_prev: float
    starter: bool  # started in the season or the one before (round 3)
    rank: float  # scaled worth rank: 1/32 is the best quarterback, 1.0 the last starter's rank
    worth_rel: float = 0.0  # his V over the median V of the position's league starters by worth (round 4)

    @property
    def share_max(self) -> float:
        return max(self.share, self.share_prev)


@dataclass(frozen=True)
class SeasonReads:
    shares: Mapping[tuple[str, int], float]
    starts: frozenset[tuple[str, int]]
    worth: Mapping[tuple[str, int], tuple[str, float]]  # his season position and V
    pools: Mapping[tuple[str, int], np.ndarray]  # every V at a position and season

    @staticmethod
    def of(values: pd.DataFrame) -> "SeasonReads":
        frame = values.assign(club_share=club_shares(values))
        ordered = frame.sort_values("club_share", ascending=False, kind="stable")
        slot = ordered.groupby(["season", "team", "pos"]).cumcount()
        starts = frozenset(
            (str(p), int(s))
            for p, s, pos, k in zip(ordered["player_id"], ordered["season"], ordered["pos"], slot, strict=True)
            if k < STARTERS[str(pos)]
        )
        keys = list(zip(frame["player_id"].astype(str), frame["season"].astype(int), strict=True))
        shares = dict(zip(keys, frame["share"].astype(float), strict=True))
        worth = dict(zip(keys, zip(frame["pos"].astype(str), frame["V"].astype(float), strict=True), strict=True))
        pools = {
            (str(pos), int(str(season))): group["V"].to_numpy(float)
            for (pos, season), group in frame.groupby(["pos", "season"])
        }
        return SeasonReads(shares, starts, worth, pools)

    def rank(self, player: str, position: str, season: int) -> float:
        held = self.worth.get((player, season))
        if held is None:
            pool = self.pools.get((position, season), np.empty(0))
            return (len(pool) + 1) / (LEAGUE_CLUBS * STARTERS[position])
        pos, v = held
        return scaled_rank(v, self.pools[pos, season], pos)

    def worth_rel(self, player: str, season: int) -> float:
        held = self.worth.get((player, season))
        if held is None:
            return 0.0
        pos, v = held
        median = starters_median(self.pools[pos, season], pos)
        return v / median if median > 0 else 0.0

    def read(self, player: str, position: str, season: int) -> SeasonRead:
        return SeasonRead(
            self.shares.get((player, season), 0.0),
            self.shares.get((player, season - 1), 0.0),
            (player, season) in self.starts or (player, season - 1) in self.starts,
            self.rank(player, position, season),
            self.worth_rel(player, season),
        )
