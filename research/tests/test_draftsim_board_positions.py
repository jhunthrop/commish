"""A board prospect's position settled over the boards (Lane 326): each board votes its label, a generic label
only when none is specific, a tie to ESPN, then PFN, then PFF. The fixture rows are the 2027 boards' real
disagreements read on 2026-12-10, and a round trip on the parity test database."""

import os
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

import pytest
from sqlalchemy import Engine, select

from research.db.engine import make_engine
from research.db.schema import PROSPECTS
from research.db.url import sqlalchemy_url
from research.draftsim.boards import BoardEntry
from research.draftsim.boards.espn import ESPN_BOARD
from research.draftsim.boards.pff import PFF_BOARD
from research.draftsim.boards.pfn import PFN_BOARD
from research.draftsim.positions import is_generic
from research.draftsim.prospects import ingest_board, settle_positions, settled_position
from research.parity import databases

_DRAFT: Final = 2027
_NOW: Final = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
_DATABASE: Final = "parity_test_lane326_positions"


@pytest.mark.parametrize(
    ("labels", "settled"),
    [
        # Cayden Green (PFF 29): a college tackle both other boards project at guard.
        ({PFF_BOARD: "T", PFN_BOARD: "OG", ESPN_BOARD: "OG"}, ("IOL", "OG")),
        # Samson Okunlola (PFF 282): one each, the tie to PFN over PFF.
        ({PFF_BOARD: "T", PFN_BOARD: "OG"}, ("IOL", "OG")),
        # McKale Boley (PFF 140): PFN's generic OL does not outvote a specific tackle.
        ({PFF_BOARD: "T", PFN_BOARD: "OL"}, ("OT", "T")),
        # A board alone with a generic label still names him.
        ({PFN_BOARD: "OL"}, ("IOL", "OL")),
        # Emmanuel Oyebadejo (PFF 183): DT/EDGE reads its first position, two interior votes to one edge.
        ({PFF_BOARD: "ED", PFN_BOARD: "DT/EDGE", ESPN_BOARD: "DT"}, ("IDL", "DT")),
        # Devan Thompkins (PFF 59): two edge votes to one interior.
        ({PFF_BOARD: "ED", PFN_BOARD: "DT", ESPN_BOARD: "EDGE"}, ("EDGE", "EDGE")),
        # Earl Little Jr. (PFF 179) and Chris Peal (PFF 232): PFN's nickel back and corner over PFF's safety.
        ({PFF_BOARD: "S", PFN_BOARD: "NB"}, ("CB", "NB")),
        ({PFF_BOARD: "S", PFN_BOARD: "CB"}, ("CB", "CB")),
        # Agreement keeps the label of the board that breaks ties.
        ({PFF_BOARD: "S", PFN_BOARD: "SAF", ESPN_BOARD: "S"}, ("S", "S")),
    ],
)
def test_the_boards_vote_on_a_position(labels: dict[str, str], settled: tuple[str, str]) -> None:
    assert settled_position(labels) == settled


def test_generic_labels_are_the_line_and_secondary_words() -> None:
    assert [is_generic(s) for s in ("OL", "dl", "DB", "OG", "S", "DT/EDGE")] == [True, True, True, False, False, False]


@dataclass(frozen=True)
class _Board:
    name: str
    entries: Sequence[BoardEntry]

    def read(self, now: datetime) -> list[BoardEntry]:
        del now
        return list(self.entries)


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    if "PARITY_DATABASE_URL" not in os.environ:
        pytest.skip("needs a Postgres for scratch databases")
    built = make_engine(sqlalchemy_url(databases.build_with_alembic(_DATABASE)))
    try:
        yield built
    finally:
        built.dispose()
        databases.drop(_DATABASE)


def test_a_board_prospect_takes_the_boards_settled_position(engine: Engine) -> None:
    green, smith = BoardEntry("Cayden Green", "T", "Missouri", 29), BoardEntry("Carter Smith", "T", "Indiana", 42)
    boards = (
        _Board(PFF_BOARD, [green, smith]),
        _Board(ESPN_BOARD, [BoardEntry("Cayden Green", "OG", "Missouri", 40)]),
        _Board(PFN_BOARD, [BoardEntry("Cayden Green", "OG", "Missouri", 35), BoardEntry("Carter Smith", "OT", "Indiana", 50)]),
    )  # fmt: skip
    labels: dict[str, dict[str, str]] = {}
    with engine.begin() as conn:
        for board in boards:
            for prospect_id, spelling in ingest_board(conn, board, _DRAFT, _NOW).labels.items():
                labels.setdefault(prospect_id, {})[board.name] = spelling
        moved = settle_positions(conn, labels)
        rows = dict(
            conn.execute(select(PROSPECTS.c.name, PROSPECTS.c.position).where(PROSPECTS.c.draft_year == _DRAFT)).all()
        )
    assert labels["board:2027:cayden green:missouri"] == {PFF_BOARD: "T", ESPN_BOARD: "OG", PFN_BOARD: "OG"}
    assert moved == 1
    assert rows == {"Cayden Green": "IOL", "Carter Smith": "OT"}
