"""PFF'S BIG BOARD (Lane 317): the coming class, whole, in one request.

`GET https://www.pff.com/api/college/big_board?season=<draft year>&version=5` answers 200 with no sign-in.
Top level: `groups, players, teams, last_updated_at, nfl_teams, needs, nfl_draft_season`. Each player
carries `name`, `position` (PFF's codes: QB HB WR TE T G C ED DI LB CB S K P), `pff_rank` (1..328 on
2026-12-08) and `college`, the school as College Football Data spells most of them (`team.city` matched it
on every player read on 2026-12-09, and stands in when `college` is blank). PFF gives no position rank, so
it is the place in rank order within the position group.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from research.draftsim.boards.entry import BoardEntry
from research.draftsim.boards.reading import fetch_object, objects, optional_text, position_ranks, text, whole
from research.pipeline.http import Fetcher

PFF_BOARD: Final = "pff_board"
PFF_URL: Final = "https://www.pff.com/api/college/big_board?season={draft_year}&version=5"


def _school(player: Mapping[str, object]) -> str | None:
    team = player.get("team")
    city = team.get("city") if isinstance(team, dict) else None
    return optional_text(player.get("college")) or optional_text(city)


@dataclass(frozen=True)
class PffBoard:
    fetcher: Fetcher
    draft_year: int
    name: str = PFF_BOARD

    def read(self, now: datetime) -> list[BoardEntry]:
        del now  # the board is today's; PFF keeps no history to ask for
        body = fetch_object(self.fetcher, PFF_URL.format(draft_year=self.draft_year), self.name)
        players = objects(body.get("players"), self.name, "players")
        rows = [
            (
                text(p.get("name"), self.name, f"player {n}'s name"),
                text(p.get("position"), self.name, f"player {n}'s position"),
                _school(p),
                whole(p.get("pff_rank"), self.name, f"player {n}'s pff_rank"),
            )
            for n, p in enumerate(players)
        ]
        places = position_ranks([(rank, position) for _, position, _, rank in rows])
        return [
            BoardEntry(name, position, school, rank, place)
            for (name, position, school, rank), place in zip(rows, places, strict=True)
        ]
