"""THE COMBINE'S MEASUREMENTS (Lane 311), nflverse's `combine.csv` (2000 on), into `nfl_combine`.

A drill not run is NULL, never 0. Height arrives as feet-inches (`6-2`) and is stored in inches. A player is
keyed by his pfr id, else his cfb id, else his season, name and school (595 rows carry neither id on
2026-12-09). The drafting club is a full name in the file (`St. Louis Rams`) and today's code in the table.
Current state: each pass upserts the file.
"""

import re
from collections.abc import Sequence
from datetime import datetime
from typing import Final

from sqlalchemy import Connection

from research.db.schema import NFL_COMBINE
from research.pipeline.nflverse.cells import int_cell, number_cell, text_cell
from research.pipeline.nflverse.client import NflverseClient
from research.pipeline.nflverse.config import Files, Releases
from research.pipeline.nflverse.csv import CsvRow
from research.pipeline.nflverse.franchises import team_code_for_name
from research.pipeline.table_writes import upsert_rows

_HEIGHT: Final = re.compile(r"^(\d)-(\d{1,2})$")
_INCHES_PER_FOOT: Final = 12
_FLOAT_DRILLS: Final = ("forty", "vertical", "cone", "shuttle")
_WHOLE_DRILLS: Final = ("wt", "bench", "broad_jump")


def height_inches(text: str | None) -> int | None:
    """`6-2` is 74; anything else (blank, a bare number) is NULL."""
    if text is None:
        return None
    match = _HEIGHT.fullmatch(text.strip())
    return None if match is None else int(match[1]) * _INCHES_PER_FOOT + int(match[2])


def combine_id(row: CsvRow, season: int, name: str) -> str:
    pfr_id, cfb_id = text_cell(row, "pfr_id"), text_cell(row, "cfb_id")
    if pfr_id is not None:
        return f"pfr:{pfr_id}"
    if cfb_id is not None:
        return f"cfb:{cfb_id}"
    return f"name:{season}:{name}:{text_cell(row, 'school') or ''}"


def map_combine(rows: Sequence[CsvRow], read_at: datetime) -> list[dict[str, object]]:
    entries: dict[str, dict[str, object]] = {}
    for row in rows:
        season, name, position = int_cell(row, "season"), text_cell(row, "player_name"), text_cell(row, "pos")
        if season is None or name is None or position is None:
            continue
        draft_team = text_cell(row, "draft_team")
        key = combine_id(row, season, name)
        entries[key] = {
            "combine_id": key,
            "season": season,
            "pfr_id": text_cell(row, "pfr_id"),
            "cfb_id": text_cell(row, "cfb_id"),
            "player_name": name,
            "position": position,
            "school": text_cell(row, "school"),
            "draft_team": None if draft_team is None else team_code_for_name(draft_team),
            "draft_overall": int_cell(row, "draft_ovr"),
            "ht_in": height_inches(text_cell(row, "ht")),
            **{drill: number_cell(row, drill) for drill in _FLOAT_DRILLS},
            **{drill: int_cell(row, drill) for drill in _WHOLE_DRILLS},
            "as_of": read_at,
        }
    return [entries[key] for key in sorted(entries)]


def ingest_combine(conn: Connection, client: NflverseClient, now: datetime) -> int:
    rows = map_combine(client.get_csv(Releases.COMBINE, Files.COMBINE), now)
    return upsert_rows(conn, NFL_COMBINE, rows)
