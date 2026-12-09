"""PRO FOOTBALL NETWORK'S BIG BOARD (Lane 317): the whole board from the page's React flight data.

`GET https://www.profootballnetwork.com/nfl-draft-hq/big-board` answers 200 to a plain request (robots.txt does
not block the path). The page is Next.js: its server payload arrives as `self.__next_f.push([1,"..."])` script
strings, each a JSON string literal, which together are lines of `<id>:<json>`. The board is the object holding
`analystNames`: its `rows` hold every prospect (`id, slug, name, rank, position, positionRank, school,
conference, ranks, avg, adp`, to rank 388 on 2026-12-09) and its `year` names the class. `boardTop` (the top 50)
and the JSON-LD list (50) are ignored. A page whose year is not the draft's, or with no board, is drift.

PFN's positions include `OC`, `NB`, `SAF` and pairs such as `DT/EDGE` (`research.draftsim.positions`).
"""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from research.draftsim.boards.entry import BoardEntry
from research.draftsim.boards.reading import fetch_ok, objects, optional_text, optional_whole, parse_json, text, whole
from research.draftsim.positions import position_group
from research.errors import SchemaDriftError
from research.pipeline.http import Fetcher

PFN_BOARD: Final = "pfn_board"
PFN_URL: Final = "https://www.profootballnetwork.com/nfl-draft-hq/big-board"
_PUSH: Final = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)')
_BOARD_KEY: Final = '"analystNames"'


def flight_data(page: str, board: str) -> str:
    """Every flight-data string on the page, decoded and joined in order."""
    chunks = [parse_json(match.group(1), board, "a flight-data string") for match in _PUSH.finditer(page)]
    return "".join(chunk for chunk in chunks if isinstance(chunk, str))


def _objects_holding(value: object, key: str) -> Iterator[Mapping[str, object]]:
    if isinstance(value, dict):
        if key in value:
            yield value
        for child in value.values():
            yield from _objects_holding(child, key)
    elif isinstance(value, list):
        for child in value:
            yield from _objects_holding(child, key)


def board_object(flight: str, board: str) -> Mapping[str, object]:
    for line in flight.split("\n"):
        if _BOARD_KEY not in line:
            continue
        _, _, payload = line.partition(":")
        for found in _objects_holding(parse_json(payload, board, "the board's flight line"), _BOARD_KEY.strip('"')):
            return found
    raise SchemaDriftError(f"{board}: no object with {_BOARD_KEY} in the page's flight data.")


@dataclass(frozen=True)
class PfnBoard:
    fetcher: Fetcher
    draft_year: int
    name: str = PFN_BOARD

    def read(self, now: datetime) -> list[BoardEntry]:
        del now  # the board is today's; the page keeps no history to ask for
        found = board_object(flight_data(fetch_ok(self.fetcher, PFN_URL, self.name).text(), self.name), self.name)
        year = found.get("year")
        if str(year) != str(self.draft_year):
            raise SchemaDriftError(f"{self.name}: the page's board is year {year!r}, not the {self.draft_year} draft.")
        return [self._entry(n, row) for n, row in enumerate(objects(found.get("rows"), self.name, "rows"))]

    def _entry(self, n: int, row: Mapping[str, object]) -> BoardEntry:
        position = text(row.get("position"), self.name, f"row {n}'s position")
        position_group(position)
        return BoardEntry(
            name=text(row.get("name"), self.name, f"row {n}'s name"),
            position=position,
            school=optional_text(row.get("school")),
            rank=whole(row.get("rank"), self.name, f"row {n}'s rank"),
            position_rank=optional_whole(row.get("positionRank")),
        )
