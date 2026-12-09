"""Draft outcomes (Lane 311): a pick with no gsis id is kept, a moved franchise stores today's code, and a
re-read with a grown outcome updates the row and its `read_at`. Real rows cut 2026-12-09."""

import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Final

import pytest
from sqlalchemy import Engine, func, select

from research.db.engine import make_engine
from research.db.schema import NFL_DRAFT_OUTCOMES
from research.db.url import sqlalchemy_url
from research.parity import databases
from research.pipeline.nflverse.client import NflverseClient
from research.pipeline.nflverse.config import Files
from research.pipeline.nflverse.draft_outcomes import ingest_draft_outcomes, map_draft_outcomes
from research.pipeline.nflverse.franchises import NFLVERSE_TEAM_CODES
from research.tests.nflverse_fixtures import TESTDATA, FixtureFetcher, fixture_rows

_FIXTURE: Final = "draft_picks_outcomes_sample.csv"
_READ_AT: Final = datetime(2026, 12, 9, 5, 0, tzinfo=UTC)
_DATABASE: Final = "parity_test_lane311_outcomes"
_NO_GSIS: Final = (1990, 16)
_SAN_DIEGO_PICK: Final = (1995, 200)
_OAKLAND_PICK: Final = (2014, 5)
_RAIDERS_PICK: Final = (2020, 12)
_GROWN: Final = 999
_UNPLAYED_PICK: Final = (2010, 250)
_LAMAR: Final = (2018, 32)


def _by_pick() -> dict[tuple[int, int], dict[str, object]]:
    rows = map_draft_outcomes(fixture_rows(_FIXTURE), _READ_AT)
    return {(int(str(r["season"])), int(str(r["pick"]))): r for r in rows}


def test_outcomes_keep_picks_without_gsis() -> None:
    picks = _by_pick()
    assert len(picks) == len(fixture_rows(_FIXTURE))
    assert picks[_NO_GSIS]["player_id"] is None
    assert picks[_NO_GSIS]["player_name"] == "James Williams"


def test_outcomes_franchise_map() -> None:
    picks = _by_pick()
    assert picks[_SAN_DIEGO_PICK]["team"] == "LAC"
    assert picks[_OAKLAND_PICK]["team"] == "LV"
    assert picks[_RAIDERS_PICK]["team"] == "LV"
    assert {str(p["team"]) for p in picks.values()} <= set(NFLVERSE_TEAM_CODES)


def test_blank_outcomes_are_null() -> None:
    zac = _by_pick()[_UNPLAYED_PICK]
    assert zac["w_av"] is None
    assert zac["games"] is None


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


def _grown_body() -> bytes:
    lines = (TESTDATA / _FIXTURE).read_text().splitlines()
    header = lines[0].split(",")
    car_av = header.index("car_av")
    out = [lines[0]]
    for line in lines[1:]:
        cells = line.split(",")
        if (int(cells[0]), int(cells[2])) == _LAMAR:
            cells[car_av] = str(_GROWN)
        out.append(",".join(cells))
    return ("\n".join(out) + "\n").encode()


def test_outcomes_update_av(engine: Engine) -> None:
    later = _READ_AT + timedelta(days=7)
    with engine.begin() as conn:
        written = ingest_draft_outcomes(
            conn,
            NflverseClient(FixtureFetcher(bodies={Files.DRAFT_PICKS: (TESTDATA / _FIXTURE).read_bytes()})),
            _READ_AT,
        )
        ingest_draft_outcomes(conn, NflverseClient(FixtureFetcher(bodies={Files.DRAFT_PICKS: _grown_body()})), later)
        count = conn.execute(select(func.count()).select_from(NFL_DRAFT_OUTCOMES)).scalar_one()
        car_av, read_at = conn.execute(
            select(NFL_DRAFT_OUTCOMES.c.car_av, NFL_DRAFT_OUTCOMES.c.read_at).where(
                NFL_DRAFT_OUTCOMES.c.season == _LAMAR[0],
                NFL_DRAFT_OUTCOMES.c.pick == _LAMAR[1],
            )
        ).one()
    assert count == written
    assert car_av == _GROWN
    assert read_at == later
