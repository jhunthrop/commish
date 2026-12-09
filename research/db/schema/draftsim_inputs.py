"""THE MOCK DRAFT'S ON-FIELD INPUTS (revision 0027, Lane 312).

`nfl_player_seasons`: one row per player and regular season, every position, from nflverse's
`snap_counts_<season>.csv` (offense, defense and special teams snaps, 2013 on) and
`stats_player_week_<season>.csv` (the season sums of the stats the value model reads, kept in
`stats` under nflverse's own column names). Current state per season: a re-read of a season replaces
its rows. A player is keyed by his gsis id; a snap-count row whose PFR id maps to no gsis id is kept
under `pfr:<id>` so nothing is dropped silently. `team` is the club he took the most snaps for,
`team_*_snaps` that club's season totals per phase (the sum over its games of the most snaps any of
its players took that game). `birth_date` is nflverse's, null where it has none.
"""

from typing import Final

from sqlalchemy import CheckConstraint, Column, Date, DateTime, Integer, Table, Text
from sqlalchemy.dialects.postgresql import JSONB

from research.db.schema._base import METADATA, recorded_at

NFL_PLAYER_SEASONS: Final = Table(
    "nfl_player_seasons",
    METADATA,
    Column("season", Integer, primary_key=True),
    Column("player_id", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("position", Text, nullable=False),
    Column("team", Text, nullable=False),
    Column("games", Integer, nullable=False),
    Column("offense_snaps", Integer, nullable=False),
    Column("defense_snaps", Integer, nullable=False),
    Column("st_snaps", Integer, nullable=False),
    Column("team_offense_snaps", Integer, nullable=False),
    Column("team_defense_snaps", Integer, nullable=False),
    Column("team_st_snaps", Integer, nullable=False),
    Column("birth_date", Date),
    Column("stats", JSONB, nullable=False),
    Column("as_of", DateTime(True), nullable=False),
    recorded_at(),
    CheckConstraint("games >= 0", name="nfl_player_seasons_games_ck"),
    comment="current state per season: a re-read of a season replaces its rows",
)
