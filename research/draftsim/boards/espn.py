"""ESPN'S DRAFT BOARD (Lane 317): the coming class's ranked athletes on ESPN's core API.

The list, `GET https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/seasons/<y>/draft/athletes
?limit=1000`, answers `{count, pageCount, items: [{"$ref"}]}`: 100 athletes on one page on 2026-12-09. A second
page would mean a board this adapter reads only part of, so it fails. Each `$ref` (served as `http://`, read
over `https://`) is an athlete with `fullName`, `position.abbreviation`, `college.$ref` (its `name` is the
school, "Ohio State"; each college is read once per read) and `attributes`, where `overall` is the board rank
and `rank` the position rank. An athlete with no college has no school.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from research.draftsim.boards.entry import BoardEntry
from research.draftsim.boards.reading import fetch_object, objects, optional_text, optional_whole, text, whole
from research.draftsim.positions import position_group
from research.errors import SchemaDriftError
from research.pipeline.http import Fetcher

ESPN_BOARD: Final = "espn_board"
ESPN_LIST_URL: Final = (
    "https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/seasons/{draft_year}/draft/athletes?limit=1000"
)
_OVERALL: Final = "overall"
_POSITION_RANK: Final = "rank"


def secure(url: str) -> str:
    return "https://" + url.removeprefix("http://") if url.startswith("http://") else url


def _ref(value: object) -> str | None:
    ref = value.get("$ref") if isinstance(value, dict) else None
    return secure(ref) if isinstance(ref, str) and ref else None


def _attributes(athlete: Mapping[str, object]) -> dict[str, object]:
    found = athlete.get("attributes")
    if not isinstance(found, list):
        return {}
    return {str(a.get("name")): a.get("value") for a in found if isinstance(a, dict)}


@dataclass(frozen=True)
class EspnBoard:
    fetcher: Fetcher
    draft_year: int
    name: str = ESPN_BOARD

    def read(self, now: datetime) -> list[BoardEntry]:
        del now  # the board is today's; ESPN keeps no history to ask for
        listing = fetch_object(self.fetcher, ESPN_LIST_URL.format(draft_year=self.draft_year), self.name)
        pages = listing.get("pageCount")
        if not isinstance(pages, int) or pages > 1:
            raise SchemaDriftError(f"{self.name}: pageCount is {pages!r}; the adapter reads one page.")
        schools: dict[str, str | None] = {}
        return [self._entry(item, schools) for item in objects(listing.get("items"), self.name, "items")]

    def _school(self, ref: str | None, schools: dict[str, str | None]) -> str | None:
        if ref is None:
            return None
        if ref not in schools:
            schools[ref] = optional_text(fetch_object(self.fetcher, ref, self.name).get("name"))
        return schools[ref]

    def _entry(self, item: Mapping[str, object], schools: dict[str, str | None]) -> BoardEntry:
        url = _ref(item)
        if url is None:
            raise SchemaDriftError(f"{self.name}: a listed athlete has no $ref.")
        athlete = fetch_object(self.fetcher, url, self.name)
        held = athlete.get("position")
        position = text(held.get("abbreviation") if isinstance(held, dict) else None, self.name, f"{url} position")
        position_group(position)
        attributes = _attributes(athlete)
        return BoardEntry(
            name=text(athlete.get("fullName"), self.name, f"{url} fullName"),
            position=position,
            school=self._school(_ref(athlete.get("college")), schools),
            rank=whole(attributes.get(_OVERALL), self.name, f"{url} overall rank"),
            position_rank=optional_whole(attributes.get(_POSITION_RANK)),
        )
