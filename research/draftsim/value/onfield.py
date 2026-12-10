"""ON-FIELD VALUE PER PLAYER AND SEASON, every position (preregistration 1.3).

`V = share x quality`. `share` is the player's snaps in his position's phase over the league's mean
club total of that phase that season (games for K and P), capped. `quality` is
`clip(1 + 0.5 x Q, 0.25, 2.0)`, `Q` the mean z-score of the position's rates, each rate shrunk toward
the position-season mean before the z-score. Pure: a frame in, a frame out.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType
from typing import Final

import numpy as np
import pandas as pd
from sqlalchemy import Connection, select

from research.db.schema import NFL_PLAYER_SEASONS
from research.draftsim.value.season_inputs import STAT_COLUMNS
from research.draftsim.value.teams_codes import pack_position

SHARE_CAP: Final = 1.1
QUALITY_SLOPE: Final = 0.5
QUALITY_FLOOR: Final = 0.25
QUALITY_CEILING: Final = 2.0
QUALIFYING_SNAPS: Final = 100
QUALIFYING_GAMES: Final = 8
SHRINK_PLAYS: Final = 100.0
SHRINK_SNAPS: Final = 300.0
SHRINK_KICKS: Final = 10.0
SHORT_SCHEDULE: Final = 16
LONG_SCHEDULE: Final = 17
LONG_SCHEDULE_FROM: Final = 2021
# Age at September 1 of the season; a missing birth date counts from this age in his first season.
SEASON_AGE_MONTH_DAY: Final = (9, 1)
FIRST_SEASON_AGE: Final = 22.0
_DAYS_PER_YEAR: Final = 365.25

PHASE_OF: Final = MappingProxyType({
    "QB": "offense", "RB": "offense", "WR": "offense", "TE": "offense", "OT": "offense", "IOL": "offense",
    "EDGE": "defense", "IDL": "defense", "LB": "defense", "CB": "defense", "S": "defense",
    "LS": "st", "K": "games", "P": "games",
})  # fmt: skip

_FG_BUCKETS: Final = ("0_19", "20_29", "30_39", "40_49", "50_59", "60_")


@dataclass(frozen=True)
class Rate:
    """One rate in a position's Q: numerator and denominator columns of the frame, its shrink, its sign."""

    numerator: Callable[[pd.DataFrame], pd.Series]
    denominator: Callable[[pd.DataFrame], pd.Series]
    shrink: float
    sign: float = 1.0
    weight: float = 1.0  # its weight in Q's weighted mean (1 for every rate of round 1)


def _col(name: str) -> Callable[[pd.DataFrame], pd.Series]:
    return lambda f: f[name]


def _sum(*terms: tuple[float, str]) -> Callable[[pd.DataFrame], pd.Series]:
    return lambda f: sum((weight * f[name] for weight, name in terms), start=pd.Series(0.0, index=f.index))


_DROPBACKS_AND_CARRIES = _sum((1, "attempts"), (1, "sacks_suffered"), (1, "carries"))
_TOUCH_CHANCES = _sum((1, "carries"), (1, "targets"))
_TACKLES = _sum((1, "def_tackles_solo"), (0.5, "def_tackle_assists"))
_BALL_PLAYS = _sum((1, "def_pass_defended"), (2, "def_interceptions"))
_OFFENSE_SNAPS = _col("offense_snaps")
_DEFENSE_SNAPS = _col("defense_snaps")
_PASS_RUSH = (
    Rate(_sum((1, "def_sacks"), (0.5, "def_qb_hits"), (0.5, "def_tackles_for_loss")), _DEFENSE_SNAPS, SHRINK_SNAPS),
)

RATES: Final[Mapping[str, tuple[Rate, ...]]] = MappingProxyType({
    "QB": (Rate(_sum((1, "passing_epa"), (1, "rushing_epa")), _DROPBACKS_AND_CARRIES, SHRINK_PLAYS),),
    "RB": (
        Rate(_sum((1, "rushing_epa"), (1, "receiving_epa")), _TOUCH_CHANCES, SHRINK_PLAYS),
        Rate(_TOUCH_CHANCES, _OFFENSE_SNAPS, SHRINK_SNAPS),
    ),
    "WR": (Rate(_col("receiving_epa"), _col("targets"), SHRINK_PLAYS), Rate(_col("targets"), _OFFENSE_SNAPS, SHRINK_SNAPS)),
    "TE": (Rate(_col("receiving_epa"), _col("targets"), SHRINK_PLAYS), Rate(_col("targets"), _OFFENSE_SNAPS, SHRINK_SNAPS)),
    "OT": (
        Rate(_col("team_sacks"), _col("team_dropbacks"), SHRINK_PLAYS, -1.0),
        Rate(_col("team_rushing_epa"), _col("team_carries"), SHRINK_PLAYS),
    ),
    "IOL": (
        Rate(_col("team_sacks"), _col("team_dropbacks"), SHRINK_PLAYS, -1.0),
        Rate(_col("team_rushing_epa"), _col("team_carries"), SHRINK_PLAYS),
    ),
    "EDGE": _PASS_RUSH,
    "IDL": _PASS_RUSH,
    "LB": (
        Rate(_TACKLES, _DEFENSE_SNAPS, SHRINK_SNAPS),
        Rate(_sum((1, "def_tackles_for_loss"), (1, "def_sacks")), _DEFENSE_SNAPS, SHRINK_SNAPS),
        Rate(_sum((1, "def_pass_defended"), (1, "def_interceptions")), _DEFENSE_SNAPS, SHRINK_SNAPS),
    ),
    "CB": (Rate(_BALL_PLAYS, _DEFENSE_SNAPS, SHRINK_SNAPS),),
    "S": (Rate(_BALL_PLAYS, _DEFENSE_SNAPS, SHRINK_SNAPS), Rate(_TACKLES, _DEFENSE_SNAPS, SHRINK_SNAPS)),
    "K": (Rate(_col("fg_made_over_expected"), _col("fg_att"), SHRINK_KICKS),),
    "P": (Rate(_col("pt_net_yards"), _col("pt_att"), SHRINK_KICKS), Rate(_col("pt_inside_20"), _col("pt_att"), SHRINK_KICKS)),
    "LS": (),
})  # fmt: skip


def load_player_seasons(conn: Connection, last_season: int) -> pd.DataFrame:
    """Every stored season through `last_season`, the stats flattened into columns (absent = 0)."""
    table = NFL_PLAYER_SEASONS
    rows = conn.execute(select(table).where(table.c.season <= last_season)).mappings().all()
    return player_seasons_frame([dict(row) for row in rows])


def player_seasons_frame(rows: list[dict[str, object]]) -> pd.DataFrame:
    """The table's rows as a frame with one column per stat."""
    base = [{key: value for key, value in row.items() if key != "stats"} for row in rows]
    frame = pd.DataFrame(base)
    stats = pd.DataFrame([row.get("stats") or {} for row in rows], index=frame.index)
    for column in STAT_COLUMNS:
        frame[column] = pd.to_numeric(stats[column], errors="coerce").fillna(0.0) if column in stats else 0.0
    return frame


def _with_team_rates(frame: pd.DataFrame) -> pd.DataFrame:
    """The primary club's season sacks, dropbacks, carries and rushing EPA on every row (the line's rates)."""
    grouped = frame.groupby(["season", "team"])
    team = pd.DataFrame({
        "team_sacks": grouped["sacks_suffered"].sum(),
        "team_dropbacks": grouped["attempts"].sum() + grouped["sacks_suffered"].sum(),
        "team_carries": grouped["carries"].sum(),
        "team_rushing_epa": grouped["rushing_epa"].sum(),
    }).reset_index()  # fmt: skip
    return frame.merge(team, on=["season", "team"], how="left")


def _with_kicks(frame: pd.DataFrame) -> pd.DataFrame:
    """Field goals made over the league's make rate by distance bucket that season."""
    out = frame.copy()
    out["fg_att"] = 0.0
    out["fg_made_over_expected"] = 0.0
    for bucket in _FG_BUCKETS:
        made, missed = out[f"fg_made_{bucket}"], out[f"fg_missed_{bucket}"]
        attempts = made + missed
        season_made = made.groupby(out["season"]).transform("sum")
        season_attempts = attempts.groupby(out["season"]).transform("sum")
        rate = (season_made / season_attempts.where(season_attempts > 0)).fillna(0.0)
        out["fg_att"] += attempts
        out["fg_made_over_expected"] += made - attempts * rate
    return out


def _phase_amount(frame: pd.DataFrame) -> pd.Series:
    phase = frame["pos"].map(PHASE_OF)
    amount = pd.Series(0.0, index=frame.index)
    for name, column in (
        ("offense", "offense_snaps"),
        ("defense", "defense_snaps"),
        ("st", "st_snaps"),
        ("games", "games"),
    ):
        amount = amount.where(phase != name, frame[column].astype(float))
    return amount


def _league_phase_totals(frame: pd.DataFrame) -> pd.DataFrame:
    clubs = frame.drop_duplicates(["season", "team"])
    totals = clubs.groupby("season")[["team_offense_snaps", "team_defense_snaps", "team_st_snaps"]].mean()
    totals["games"] = frame.groupby("season")["games"].max()
    return totals.rename(
        columns={"team_offense_snaps": "offense", "team_defense_snaps": "defense", "team_st_snaps": "st"}
    )


def _shares(frame: pd.DataFrame) -> pd.Series:
    totals = _league_phase_totals(frame)
    phase = frame["pos"].map(PHASE_OF)
    denominator = pd.Series(
        [totals.at[season, name] for season, name in zip(frame["season"], phase, strict=True)], index=frame.index
    )
    return (frame["phase_amount"] / denominator.where(denominator > 0)).fillna(0.0).clip(0.0, SHARE_CAP)


def _qualifies(frame: pd.DataFrame) -> pd.Series:
    by_games = frame["pos"].isin(("K", "P"))
    return (by_games & (frame["games"] >= QUALIFYING_GAMES)) | (~by_games & (frame["phase_amount"] >= QUALIFYING_SNAPS))


def _rate_z(group: pd.DataFrame, rate: Rate) -> pd.Series:
    numerator, denominator = rate.numerator(group).astype(float), rate.denominator(group).astype(float)
    qualified = group["qualifies"]
    pooled_den = denominator[qualified].sum()
    mean_rate = numerator[qualified].sum() / pooled_den if pooled_den > 0 else 0.0
    shrunk = (numerator + rate.shrink * mean_rate) / (denominator + rate.shrink)
    reference = shrunk[qualified]
    spread = float(reference.std(ddof=0)) if len(reference) > 1 else 0.0
    if spread <= 0 or not np.isfinite(spread):
        return pd.Series(0.0, index=group.index)
    return rate.sign * (shrunk - float(reference.mean())) / spread


def _quality(frame: pd.DataFrame, rates_by_position: Mapping[str, tuple[Rate, ...]]) -> pd.Series:
    quality = pd.Series(1.0, index=frame.index)
    for (pos, _season), group in frame.groupby(["pos", "season"]):
        rates = rates_by_position[str(pos)]
        if not rates:
            continue
        weighted = (rate.weight * _rate_z(group, rate) for rate in rates)
        q = sum(weighted, start=pd.Series(0.0, index=group.index)) / sum(rate.weight for rate in rates)
        quality.loc[group.index] = (1.0 + QUALITY_SLOPE * q).clip(QUALITY_FLOOR, QUALITY_CEILING)
    return quality


def _ages(frame: pd.DataFrame) -> pd.Series:
    month, day = SEASON_AGE_MONTH_DAY
    first = frame.groupby("player_id")["season"].transform("min")
    fallback = FIRST_SEASON_AGE + (frame["season"] - first).astype(float)
    ages = [
        (date(int(season), month, day) - born).days / _DAYS_PER_YEAR if isinstance(born, date) else np.nan
        for season, born in zip(frame["season"], frame["birth_date"], strict=True)
    ]
    return pd.Series(ages, index=frame.index, dtype=float).fillna(fallback)


def full_schedule(season: int) -> int:
    """A complete regular season's games per club: 16 through 2020, 17 since."""
    return LONG_SCHEDULE if season >= LONG_SCHEDULE_FROM else SHORT_SCHEDULE


def _club_games(frame: pd.DataFrame) -> pd.Series:
    """Each row's club games that season: the most common `games` among the club's rows (ties to the larger),
    at most the schedule (QB worth round 2, amendment A1)."""
    counts = frame.groupby(["season", "team"])["games"].agg(lambda g: max(g.mode()))
    schedule = pd.Series([full_schedule(int(s)) for s, _ in counts.index], index=counts.index)
    club = counts.clip(upper=schedule).rename("club_games")
    return frame.join(club, on=["season", "team"])["club_games"]


def _with_availability(frame: pd.DataFrame) -> pd.DataFrame:
    """`games_share` (games over the club's games, in [0, 1]) and `in_progress` (no player has a full
    schedule's games that season) on every row."""
    club = _club_games(frame).astype(float)
    share = (frame["games"] / club.where(club > 0)).fillna(0.0).clip(0.0, 1.0)
    most = frame.groupby("season")["games"].transform("max")
    schedule = frame["season"].map(lambda s: full_schedule(int(s)))
    return frame.assign(games_share=share, in_progress=most < schedule)


def onfield_values(seasons: pd.DataFrame, rates: Mapping[str, tuple[Rate, ...]] = RATES) -> pd.DataFrame:
    """Each player-season with `pos`, `share`, `quality`, `V`, `age`, `qualifies`, `games_share` and
    `in_progress`; rows whose position maps to none of the pack's are left out. `rates` replaces round 1's
    rates (QB worth round 2's Candidate 1 replaces the QB's)."""
    frame = seasons.assign(pos=seasons["position"].map(pack_position)).dropna(subset=["pos"])
    frame = _with_kicks(_with_team_rates(frame.reset_index(drop=True)))
    frame["phase_amount"] = _phase_amount(frame)
    frame["share"] = _shares(frame)
    frame["qualifies"] = _qualifies(frame)
    frame["quality"] = _quality(frame, rates)
    frame["V"] = frame["share"] * frame["quality"]
    frame["age"] = _ages(frame)
    return _with_availability(frame)
