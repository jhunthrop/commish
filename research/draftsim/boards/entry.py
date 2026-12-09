"""One board's entry and the protocol every board adapter meets (Lane 311, moved here by Lane 317 so the
adapters can import it without importing the package that registers them)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class BoardEntry:
    name: str
    position: str
    school: str | None
    rank: int
    position_rank: int | None = None


class BoardSource(Protocol):
    @property
    def name(self) -> str: ...

    def read(self, now: datetime) -> list[BoardEntry]: ...
