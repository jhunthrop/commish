"""Prospects and board ranks (Lane 311): CFBD's recorded 2025 picks become prospects with their pre-draft ranks
on the draft's eve, a board keeps one rank per day and a same-day re-read replaces it, names match through
suffixes and punctuation, an unmatched entry is created and counted, and a missing key fails before any
request. Recorded responses, no network."""

import os
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Final

import pytest
from sqlalchemy import Engine, func, select

from research.db.engine import make_engine
from research.db.schema import PROSPECT_BOARD_RANKS, PROSPECTS
from research.db.url import sqlalchemy_url
from research.draftsim.boards import BoardEntry
from research.draftsim.cfbd import CFBD_KEY_VARIABLE, CfbdClient, CfbdError, cfbd_api_key
from research.draftsim.positions import POSITIONS, position_group
from research.draftsim.prospects import (
    CFBD_PREDRAFT_SOURCE,
    draft_eve,
    ingest_board,
    ingest_cfbd_prospects,
    match_prospect,
    normalised,
)
from research.errors import ConfigurationError, SchemaDriftError
from research.parity import databases
from research.pipeline.http import HttpResponse
from research.tests.nflverse_fixtures import TESTDATA

_RECORDED: Final = TESTDATA.parent / "draftsim" / "cfbd_draft_picks_2025.json"
_DRAFT: Final = 2025
_NOW: Final = datetime(2026, 12, 9, 5, 0, tzinfo=UTC)
_DATABASE: Final = "parity_test_lane311_prospects"
_CARTER_RANK: Final = 1


@dataclass
class _RecordedFetcher:
    body: bytes
    status: int = 200
    requested: list[str] = field(default_factory=list)

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> HttpResponse:
        self.requested.append(url)
        return HttpResponse(self.status, self.body)

    def stream(self, url: str, headers: Mapping[str, str] | None = None) -> tuple[int, Iterator[bytes]]:
        raise AssertionError("CFBD is never streamed")


@dataclass
class _Board:
    entries: list[BoardEntry]
    name: str = "test_board"

    def read(self, now: datetime) -> list[BoardEntry]:
        return self.entries


def _client(status: int = 200) -> CfbdClient:
    return CfbdClient(_RecordedFetcher(_RECORDED.read_bytes(), status), "test-key")


def test_cfbd_key_missing_fails_fast() -> None:
    with pytest.raises(ConfigurationError, match=CFBD_KEY_VARIABLE):
        cfbd_api_key({})
    with pytest.raises(ConfigurationError, match=CFBD_KEY_VARIABLE):
        CfbdClient(_RecordedFetcher(b"[]"), "  ")
    assert cfbd_api_key({CFBD_KEY_VARIABLE: " k "}) == "k"


def test_a_refused_key_is_named() -> None:
    with pytest.raises(CfbdError, match=CFBD_KEY_VARIABLE):
        _client(401).draft_picks(_DRAFT)


def test_name_match_suffixes() -> None:
    assert normalised("Kelvin Banks Jr.") == normalised("kelvin banks")
    assert normalised("Marvin Harrison III") == "marvin harrison"
    assert normalised("Ja'Marr Chase") == normalised("JaMarr Chase")
    assert normalised("T.J. Watt") == "tj watt"
    assert normalised("Jaxon Smith-Njigba") == "jaxon smith njigba"


def test_positions_fold_to_the_contract_list() -> None:
    assert position_group("Defensive Edge") == "EDGE"
    assert position_group("Outside Linebacker") == "EDGE"
    assert position_group("Center") == "IOL"
    assert position_group("Defensive Back") == "CB"
    assert {position_group(p) for p in POSITIONS} == set(POSITIONS)
    with pytest.raises(SchemaDriftError):
        position_group("Rover")


def test_draft_eve() -> None:
    assert draft_eve(_DRAFT) == date(2025, 4, 23)
    with pytest.raises(ConfigurationError):
        draft_eve(1990)


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    if "PARITY_DATABASE_URL" not in os.environ:
        pytest.skip("needs a Postgres for scratch databases")
    built = make_engine(sqlalchemy_url(databases.build_with_alembic(_DATABASE)))
    try:
        with built.begin() as conn:
            ingest_cfbd_prospects(conn, _client(), _DRAFT, _NOW)
        yield built
    finally:
        built.dispose()
        databases.drop(_DATABASE)


def test_cfbd_prospects_and_predraft_ranks(engine: Engine) -> None:
    with engine.connect() as conn:
        prospects = conn.execute(select(func.count()).select_from(PROSPECTS)).scalar_one()
        carter = conn.execute(
            select(PROSPECT_BOARD_RANKS).join(PROSPECTS).where(PROSPECTS.c.name == "Abdul Carter")
        ).one()
        minor = conn.execute(
            select(func.count())
            .select_from(PROSPECT_BOARD_RANKS.join(PROSPECTS))
            .where(PROSPECTS.c.name == "Kobee Minor")
        ).scalar_one()
        position = conn.execute(select(PROSPECTS.c.position).where(PROSPECTS.c.name == "Abdul Carter")).scalar_one()
    assert prospects == len(_RECORDED.read_text().split('"collegeAthleteId"')) - 1
    assert (carter.source, carter.rank, carter.read_on) == (CFBD_PREDRAFT_SOURCE, _CARTER_RANK, date(2025, 4, 23))
    assert position == "EDGE"
    assert minor == 0


def test_name_match_through_board(engine: Engine) -> None:
    with engine.connect() as conn:
        found = match_prospect(conn, BoardEntry("Jason Marshall", "CB", "Florida", 200), _DRAFT)
    assert found is not None
    assert found.startswith("cfbd:")


def _rows(engine: Engine, source: str) -> list[tuple[str, date, int]]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(PROSPECT_BOARD_RANKS.c.prospect_id, PROSPECT_BOARD_RANKS.c.read_on, PROSPECT_BOARD_RANKS.c.rank)
            .where(PROSPECT_BOARD_RANKS.c.source == source)
            .order_by(PROSPECT_BOARD_RANKS.c.read_on)
        ).all()
    return [(r.prospect_id, r.read_on, r.rank) for r in rows]


def test_board_rank_per_day(engine: Engine) -> None:
    board = _Board([BoardEntry("Cam Ward", "QB", "Miami", 2)], name="per_day_board")
    with engine.begin() as conn:
        ingest_board(conn, board, _DRAFT, _NOW)
        ingest_board(conn, board, _DRAFT, _NOW + timedelta(days=1))
    assert [day for _, day, _ in _rows(engine, "per_day_board")] == [_NOW.date(), _NOW.date() + timedelta(days=1)]


def test_same_day_reread_replaces(engine: Engine) -> None:
    with engine.begin() as conn:
        ingest_board(conn, _Board([BoardEntry("Cam Ward", "QB", "Miami", 2)], name="reread_board"), _DRAFT, _NOW)
        later = _NOW + timedelta(hours=3)
        ingest_board(conn, _Board([BoardEntry("Cam Ward", "QB", "Miami", 1)], name="reread_board"), _DRAFT, later)
    rows = _rows(engine, "reread_board")
    assert len(rows) == 1
    assert rows[0][2] == 1


def test_unmatched_created_and_counted(engine: Engine) -> None:
    board = _Board(
        [BoardEntry("Travis Hunter", "CB", "Colorado", 1), BoardEntry("Nobody Known", "S", "Nowhere State", 2)],
        name="unmatched_board",
    )
    with engine.begin() as conn:
        result = ingest_board(conn, board, _DRAFT, _NOW)
        created = conn.execute(select(PROSPECTS.c.prospect_id).where(PROSPECTS.c.name == "Nobody Known")).scalar_one()
    assert (result.written, result.unmatched) == (2, 1)
    assert created == "board:2025:nobody known:nowhere state"
