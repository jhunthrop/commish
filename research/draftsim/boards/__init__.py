"""THE BOARDS IN USE (Lane 311, adapters Lane 317): the protocol every board adapter meets, and the adapters.

An adapter reads one board as it stands on `now`, one entry per prospect. On 2026-12-09 the founder named the
boards: "we use ESPN for everything", "I pay for pff so we can get the full board", and "let's use
https://www.profootballnetwork.com/nfl-draft-hq/big-board as well and take the average position on each board
to build our board". The founder took the terms question on with those rulings (SOURCES.md). So three boards
are read: PFF's (328 deep on 2026-12-08), ESPN's (100) and PFN's (388). `research.draftsim.pack.read_board`
averages a prospect's place over them. College Football Data's pre-draft ranks stay the board history
(`research.draftsim.prospects.ingest_cfbd_prospects`).
"""

from research.draftsim.boards.entry import BoardEntry, BoardSource
from research.draftsim.boards.espn import EspnBoard
from research.draftsim.boards.pff import PffBoard
from research.draftsim.boards.pfn import PfnBoard
from research.pipeline.http import Fetcher

__all__ = ["BoardEntry", "BoardSource", "board_sources"]


def board_sources(fetcher: Fetcher, draft_year: int) -> tuple[BoardSource, ...]:
    """Every board in use for the `draft_year` class, reading through `fetcher`."""
    return (PffBoard(fetcher, draft_year), EspnBoard(fetcher, draft_year), PfnBoard(fetcher, draft_year))
