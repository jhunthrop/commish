"""A CONSENSUS BOARD SOURCE (Lane 311): the protocol every board adapter meets, and the adapters in use.

An adapter reads one public board as it stands on `now`, one entry per prospect. Only a source whose terms
allow automated use gets an adapter (spec section 5). On 2026-12-09 none qualified (SOURCES.md), so
`board_sources` gives none and the `boards` task says so; College Football Data's pre-draft ranks are the board
history (`research.draftsim.prospects.ingest_cfbd_prospects`).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from research.pipeline.http import Fetcher


@dataclass(frozen=True)
class BoardEntry:
    name: str
    position: str
    school: str | None
    rank: int
    position_rank: int | None = None


class BoardSource(Protocol):
    name: str

    def read(self, now: datetime) -> list[BoardEntry]: ...


def board_sources(fetcher: Fetcher) -> tuple[BoardSource, ...]:
    """Every board adapter in use, reading through `fetcher`. None qualified on 2026-12-09."""
    del fetcher
    return ()
