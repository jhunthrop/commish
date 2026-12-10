"""WHO OWNS A SACK: the QB's share of sack rate (QB worth round 2, Part A, Lane 327).

A QB's sack rate carried across a change of club is his; a club's carried across a change of QB is the
line's and the scheme's. `w` = movers' QB correlation over (that + changed-QB clubs' correlation), each
floored at 0, clipped to [0.2, 0.8]. Intervals by bootstrap over players (QB side) and clubs (club
side). Pure: the value model's player seasons in, a summary out.
"""

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any, Final

import numpy as np
import pandas as pd

MIN_DROPBACKS: Final = 200
W_FLOOR: Final = 0.2
W_CEILING: Final = 0.8
W_WHEN_BOTH_ZERO: Final = 0.5
BOOTSTRAP_RESAMPLES: Final = 2000
BOOTSTRAP_SEED: Final = 327
INTERVAL: Final = (2.5, 97.5)


@dataclass(frozen=True)
class Correlation:
    n: int
    groups: int
    r: float
    low: float
    high: float


def _dropbacks(frame: pd.DataFrame) -> pd.Series:
    return frame["attempts"] + frame["sacks_suffered"]


def qb_pairs(values: pd.DataFrame, seasons: Sequence[int]) -> pd.DataFrame:
    """QBs with `MIN_DROPBACKS` in both `t-1` and `t`: their sack rates, and whether the club changed."""
    qbs = values[(values["pos"] == "QB") & values["season"].isin(seasons)]
    qbs = qbs.assign(dropbacks=_dropbacks(qbs))
    qbs = qbs[qbs["dropbacks"] >= MIN_DROPBACKS]
    qbs = qbs.assign(rate=qbs["sacks_suffered"] / qbs["dropbacks"])[["player_id", "season", "team", "rate"]]
    later = qbs.assign(season=qbs["season"] - 1)
    joined = qbs.merge(later, on=["player_id", "season"], suffixes=("_before", "_after"))
    return joined.assign(moved=joined["team_before"] != joined["team_after"], group=joined["player_id"])


def team_pairs(values: pd.DataFrame, seasons: Sequence[int]) -> pd.DataFrame:
    """Every club in `t-1` and `t`: its sack rate, and whether its primary QB (most dropbacks) changed."""
    rows = values[values["season"].isin(seasons)]
    clubs = rows.drop_duplicates(["season", "team"])[["season", "team", "team_sacks", "team_dropbacks"]]
    clubs = clubs.assign(rate=clubs["team_sacks"] / clubs["team_dropbacks"].where(clubs["team_dropbacks"] > 0))
    qbs = rows[rows["pos"] == "QB"].assign(dropbacks=_dropbacks)
    primary = qbs.sort_values("dropbacks").groupby(["season", "team"]).tail(1)[["season", "team", "player_id"]]
    clubs = clubs.merge(primary, on=["season", "team"], how="left").dropna(subset=["rate"])
    later = clubs.assign(season=clubs["season"] - 1)
    joined = clubs.merge(later, on=["season", "team"], suffixes=("_before", "_after"))
    return joined.assign(changed=joined["player_id_before"] != joined["player_id_after"], group=joined["team"])


def _r(frame: pd.DataFrame) -> float:
    if len(frame) < 3:  # noqa: PLR2004 - a correlation needs three points
        return float("nan")
    return float(np.corrcoef(frame["rate_before"], frame["rate_after"])[0, 1])


def _resamples(frame: pd.DataFrame, rng: np.random.Generator) -> np.ndarray:
    """Each resample's correlation, drawing whole groups (players or clubs) with replacement."""
    groups = {key: part for key, part in frame.groupby("group")}  # noqa: C416 - dict() calls the groupby
    keys = list(groups)
    out = np.empty(BOOTSTRAP_RESAMPLES)
    for i in range(BOOTSTRAP_RESAMPLES):
        drawn = rng.choice(len(keys), size=len(keys), replace=True)
        out[i] = _r(pd.concat([groups[keys[j]] for j in drawn]))
    return out


def qb_share(r_qb: float, r_team: float) -> float:
    """`w` from the movers' QB correlation and the changed-QB clubs' correlation (Part A)."""
    qb, team = max(r_qb, 0.0), max(r_team, 0.0)
    if qb + team <= 0:
        return W_WHEN_BOTH_ZERO
    return float(np.clip(qb / (qb + team), W_FLOOR, W_CEILING))


def _summary(frame: pd.DataFrame, draws: np.ndarray) -> Correlation:
    low, high = np.nanpercentile(draws, INTERVAL)
    return Correlation(len(frame), int(frame["group"].nunique()), _r(frame), float(low), float(high))


def sack_ownership(values: pd.DataFrame, seasons: Sequence[int]) -> dict[str, Any]:
    """Part A in full: the four correlations, their counts and intervals, and `w` with its interval."""
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    qb, team = qb_pairs(values, seasons), team_pairs(values, seasons)
    subsets: dict[str, pd.DataFrame] = {
        "qb_movers": qb[qb["moved"]], "qb_stayed": qb[~qb["moved"]],
        "team_changed_qb": team[team["changed"]], "team_kept_qb": team[~team["changed"]],
    }  # fmt: skip
    draws = {name: _resamples(frame, rng) for name, frame in subsets.items()}
    shares = np.array([qb_share(a, b) for a, b in zip(draws["qb_movers"], draws["team_changed_qb"], strict=True)])
    summaries = {name: _summary(frame, draws[name]) for name, frame in subsets.items()}
    w = qb_share(summaries["qb_movers"].r, summaries["team_changed_qb"].r)
    low, high = np.nanpercentile(shares, INTERVAL)
    return {
        "seasons": [int(min(seasons)), int(max(seasons))],
        "min_dropbacks": MIN_DROPBACKS,
        "correlations": {name: asdict(c) for name, c in summaries.items()},
        "w": w,
        "w_rounded": round(w, 2),
        "w_interval": [float(low), float(high)],
    }
