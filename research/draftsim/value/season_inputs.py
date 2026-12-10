"""THE ON-FIELD INPUTS PER PLAYER AND SEASON (`research.nfl_player_seasons`, Lane 312).

Reads nflverse's `snap_counts_<season>.csv` and `stats_player_week_<season>.csv` (regular season) and
writes one row per player and season: snaps per phase, the club's phase totals, games, the primary
club and snap position, and the season sums of the stats the value model reads (`STAT_COLUMNS`).
Birth dates come from nflverse's `players.csv`. Snap rows are keyed by PFR id and mapped to gsis
through `research.players.pfr_id`; a PFR id with no gsis id is kept as `pfr:<id>` and counted.
A season is replaced whole, so a re-read is idempotent and a moved number updates.
"""

import logging
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Final

from sqlalchemy import Connection, delete, insert, select

from research.db.schema import NFL_PLAYER_SEASONS, PLAYERS
from research.draftsim.value.teams_codes import current_team_code
from research.pipeline.nflverse.client import NflverseClient, NflverseError
from research.pipeline.nflverse.config import PUBLICATION_LAG_HOURS, SEASON_TYPE, Files, Releases
from research.pipeline.nflverse.participation import game_day_as_of
from research.pipeline.nflverse.pbp import identifier, number_or_null

LOG: Final = logging.getLogger(__name__)

# The first season nflverse's snap counts carry rows for.
FIRST_SNAP_SEASON: Final = 2013
UNMAPPED_PREFIX: Final = "pfr:"

STAT_COLUMNS: Final = (
    "attempts",
    "sacks_suffered",
    "sack_yards_lost",
    "carries",
    "targets",
    "passing_epa",
    "rushing_epa",
    "receiving_epa",
    "def_tackles_solo",
    "def_tackle_assists",
    "def_tackles_for_loss",
    "def_sacks",
    "def_qb_hits",
    "def_interceptions",
    "def_pass_defended",
    "fg_made_0_19",
    "fg_made_20_29",
    "fg_made_30_39",
    "fg_made_40_49",
    "fg_made_50_59",
    "fg_made_60_",
    "fg_missed_0_19",
    "fg_missed_20_29",
    "fg_missed_30_39",
    "fg_missed_40_49",
    "fg_missed_50_59",
    "fg_missed_60_",
    "pt_att",
    "pt_net_yards",
    "pt_inside_20",
)
_PHASES: Final = ("offense", "defense", "st")


@dataclass
class _Season:
    """One player's season as it accumulates."""

    name: str = ""
    snaps: dict[str, float] = field(default_factory=lambda: dict.fromkeys(_PHASES, 0.0))
    team_snaps: Counter[str] = field(default_factory=Counter)
    positions: Counter[str] = field(default_factory=Counter)
    games: set[str] = field(default_factory=set)
    stats: dict[str, float] = field(default_factory=dict)
    stat_team: Counter[str] = field(default_factory=Counter)
    stat_position: str = ""
    as_of: datetime | None = None


@dataclass(frozen=True)
class SeasonInputsReport:
    season: int
    rows: int
    unmapped_pfr_ids: int
    stats_only: int


def _later(a: datetime | None, b: datetime) -> datetime:
    return b if a is None or b > a else a


def _add_snap_row(
    row: Mapping[str, str],
    by_pfr: Mapping[str, str],
    players: dict[str, _Season],
    club_game_max: dict[tuple[str, str, str], float],
) -> str | None:
    """Folds one snap-count row in; returns the PFR id when it maps to no gsis id."""
    pfr_id = identifier(row, "pfr_player_id")
    game_id = identifier(row, "game_id")
    team = identifier(row, "team")
    if pfr_id is None or game_id is None or team is None:
        return None
    key = by_pfr.get(pfr_id, UNMAPPED_PREFIX + pfr_id)
    season = players.setdefault(key, _Season())
    season.name = row.get("player") or season.name
    club = current_team_code(team)
    total = 0.0
    for phase in _PHASES:
        snaps = number_or_null(row, f"{phase}_snaps") or 0.0
        season.snaps[phase] += snaps
        total += snaps
        slot = (club, game_id, phase)
        club_game_max[slot] = max(club_game_max.get(slot, 0.0), snaps)
    if total > 0:
        season.games.add(game_id)
        season.team_snaps[club] += round(total)
        season.positions[row.get("position") or ""] += round(total)
    season.as_of = _later(season.as_of, game_day_as_of(row.get("pfr_game_id") or "", PUBLICATION_LAG_HOURS))
    return pfr_id if key.startswith(UNMAPPED_PREFIX) else None


def _add_stat_row(row: Mapping[str, str], players: dict[str, _Season], as_of: datetime) -> bool:
    """Folds one weekly stats row in; returns True when the player has no snap row yet."""
    player_id = identifier(row, "player_id")
    if player_id is None:
        return False
    fresh = player_id not in players
    season = players.setdefault(player_id, _Season())
    season.name = season.name or row.get("player_display_name") or row.get("player_name") or ""
    for column in STAT_COLUMNS:
        value = number_or_null(row, column)
        if value is not None:
            season.stats[column] = season.stats.get(column, 0.0) + value
    team = identifier(row, "team")
    if team is not None:
        season.stat_team[current_team_code(team)] += 1
    season.stat_position = season.stat_position or (row.get("position") or "")
    if game_id := identifier(row, "game_id"):
        season.games.add(game_id)
    season.as_of = _later(season.as_of, as_of)
    return fresh


def _club_totals(club_game_max: Mapping[tuple[str, str, str], float]) -> dict[tuple[str, str], int]:
    totals: dict[tuple[str, str], float] = defaultdict(float)
    for (club, _game, phase), snaps in club_game_max.items():
        totals[club, phase] += snaps
    return {key: round(value) for key, value in totals.items()}


def season_rows(  # noqa: PLR0913, PLR0917 - the season's three reads and the read clock
    season: int,
    snap_rows: Iterable[Mapping[str, str]],
    stat_rows: Iterable[Mapping[str, str]],
    by_pfr: Mapping[str, str],
    births: Mapping[str, date],
    read_at: datetime,
) -> tuple[list[dict[str, object]], SeasonInputsReport]:
    """The season's rows from its two files, pure."""
    players: dict[str, _Season] = {}
    club_game_max: dict[tuple[str, str, str], float] = {}
    unmapped: set[str] = set()
    for row in snap_rows:
        if row.get("game_type") == SEASON_TYPE and (missing := _add_snap_row(row, by_pfr, players, club_game_max)):
            unmapped.add(missing)
    stats_only = sum(_add_stat_row(row, players, read_at) for row in stat_rows if row.get("season_type") == SEASON_TYPE)
    totals = _club_totals(club_game_max)
    rows: list[dict[str, object]] = []
    for player_id, record in sorted(players.items()):
        team = (record.team_snaps or record.stat_team).most_common(1)
        position = record.positions.most_common(1)
        if not team:
            continue
        club = team[0][0]
        rows.append(
            {
                "season": season,
                "player_id": player_id,
                "name": record.name or player_id,
                "position": (position[0][0] if position and position[0][0] else record.stat_position) or "UNK",
                "team": club,
                "games": len(record.games),
                "offense_snaps": round(record.snaps["offense"]),
                "defense_snaps": round(record.snaps["defense"]),
                "st_snaps": round(record.snaps["st"]),
                "team_offense_snaps": totals.get((club, "offense"), 0),
                "team_defense_snaps": totals.get((club, "defense"), 0),
                "team_st_snaps": totals.get((club, "st"), 0),
                "birth_date": births.get(player_id),
                "stats": dict(sorted(record.stats.items())),
                "as_of": record.as_of or read_at,
            }
        )
    return rows, SeasonInputsReport(season, len(rows), len(unmapped), stats_only)


def _births(client: NflverseClient) -> dict[str, date]:
    births: dict[str, date] = {}
    for row in client.get_csv(Releases.PLAYERS, Files.PLAYERS):
        player_id, raw = identifier(row, "gsis_id"), identifier(row, "birth_date")
        if player_id is not None and raw is not None:
            births[player_id] = date.fromisoformat(raw[:10])
    return births


def _optional_csv(client: NflverseClient, release: str, file: str) -> list[dict[str, str]]:
    try:
        return client.get_csv(release, file)
    except NflverseError as error:
        if error.kind == "not_found":
            LOG.info("nflverse has no %s/%s yet; the season reads without it", release, file)
            return []
        raise


def ingest_player_seasons(
    conn: Connection, client: NflverseClient, seasons: Sequence[int], now: datetime
) -> list[SeasonInputsReport]:
    """Reads each season and replaces its rows; one report per season."""
    if any(season < FIRST_SNAP_SEASON for season in seasons):
        raise ValueError(f"nflverse snap counts start in {FIRST_SNAP_SEASON}; asked for {sorted(seasons)}.")
    by_pfr = {pfr: gsis for gsis, pfr in conn.execute(select(PLAYERS.c.id, PLAYERS.c.pfr_id)) if pfr is not None}
    births = _births(client)
    reports: list[SeasonInputsReport] = []
    for season in seasons:
        snaps = client.get_csv(Releases.SNAP_COUNTS, f"snap_counts_{season}.csv")
        stats = _optional_csv(client, Releases.STATS_PLAYER, f"stats_player_week_{season}.csv")
        rows, report = season_rows(season, snaps, stats, by_pfr, births, now)
        conn.execute(delete(NFL_PLAYER_SEASONS).where(NFL_PLAYER_SEASONS.c.season == season))
        if rows:
            conn.execute(insert(NFL_PLAYER_SEASONS), rows)
        LOG.info(
            "nfl_player_seasons %s: %s rows, %s PFR ids with no gsis id kept as pfr:, %s players in the stats only",
            season,
            report.rows,
            report.unmapped_pfr_ids,
            report.stats_only,
        )
        reports.append(report)
    return reports
