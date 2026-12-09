"""EVERY DRAFT PICK WITH ITS CAREER OUTCOME (Lane 311), nflverse's `draft_picks.csv`, into `nfl_draft_outcomes`.

Unlike `nfl_draft_picks` (the universe's drafted players only), every pick is kept: one with no gsis id (a
1990s pick, a late pick pfr never matched) stores a NULL `player_id`. Clubs are Pro Football Reference's
spelling in the file and today's nflverse code in the table (`SDG` is `LAC`). Current state: outcomes grow
every season (approximate value, games, Pro Bowls), so each pass upserts the file and `read_at` is that pass.
"""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import Connection

from research.db.schema import NFL_DRAFT_OUTCOMES
from research.pipeline.nflverse.cells import int_cell, text_cell
from research.pipeline.nflverse.client import NflverseClient
from research.pipeline.nflverse.config import Files, Releases
from research.pipeline.nflverse.csv import CsvRow
from research.pipeline.nflverse.franchises import current_team_code
from research.pipeline.table_writes import upsert_rows

_OUTCOME_COLUMNS = ("w_av", "car_av", "dr_av", "games", "seasons_started", "probowls", "allpro")


def map_draft_outcomes(rows: Sequence[CsvRow], read_at: datetime) -> list[dict[str, object]]:
    """One row per pick; a row missing its season, round, pick, club, name or position is not a pick."""
    entries: dict[tuple[int, int], dict[str, object]] = {}
    for row in rows:
        season, round_, pick = int_cell(row, "season"), int_cell(row, "round"), int_cell(row, "pick")
        team, name, position = text_cell(row, "team"), text_cell(row, "pfr_player_name"), text_cell(row, "position")
        if season is None or round_ is None or pick is None or team is None or name is None or position is None:
            continue
        entries[(season, pick)] = {
            "season": season,
            "pick": pick,
            "round": round_,
            "team": current_team_code(team),
            "player_name": name,
            "position": position,
            "college": text_cell(row, "college"),
            "pfr_player_id": text_cell(row, "pfr_player_id"),
            "cfb_player_id": text_cell(row, "cfb_player_id"),
            "player_id": text_cell(row, "gsis_id"),
            **{column: int_cell(row, column) for column in _OUTCOME_COLUMNS},
            "read_at": read_at,
        }
    return [entries[key] for key in sorted(entries)]


def ingest_draft_outcomes(conn: Connection, client: NflverseClient, now: datetime) -> int:
    rows = map_draft_outcomes(client.get_csv(Releases.DRAFT_PICKS, Files.DRAFT_PICKS), now)
    return upsert_rows(conn, NFL_DRAFT_OUTCOMES, rows)
