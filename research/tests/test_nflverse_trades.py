"""Trades (Lane 311): every asset of a trade is a row under its trade id, a future pick keys on its draft,
round and the club that gave it, a moved franchise stores today's code, and a repeated asset is dropped and
counted. Real rows cut 2026-12-09."""

import os
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Final

import pytest
from sqlalchemy import Engine, func, select

from research.db.engine import make_engine
from research.db.schema import NFL_TRADES
from research.db.url import sqlalchemy_url
from research.parity import databases
from research.pipeline.nflverse.client import NflverseClient
from research.pipeline.nflverse.config import Files
from research.pipeline.nflverse.trades import TradeBatch, ingest_trades, map_trades
from research.tests.nflverse_fixtures import TESTDATA, FixtureFetcher, fixture_rows

_FIXTURE: Final = "trades_sample.csv"
_READ_AT: Final = datetime(2026, 12, 9, 5, 0, tzinfo=UTC)
_DATABASE: Final = "parity_test_lane311_trades"
_WHITE_TRADE: Final = 1901
_ST_LOUIS_TRADE: Final = 706
_CONDITIONAL_TRADE: Final = 703
_REPEATED_PICK_TRADE: Final = 1918


def _batch() -> TradeBatch:
    return map_trades(fixture_rows(_FIXTURE), _READ_AT)


def _of(trade_id: int) -> list[dict[str, object]]:
    return [row for row in _batch().rows if row["trade_id"] == trade_id]


def test_trade_both_sides() -> None:
    rows = _of(_WHITE_TRADE)
    assert sorted((r["gave"], r["asset_key"]) for r in rows) == [
        ("BAL", "pick:2026:7:BAL"),
        ("LA", "pick:2027:7:LA"),
        ("LA", "player:WhitTr01"),
    ]


def test_future_pick_without_number() -> None:
    pick = next(r for r in _of(_WHITE_TRADE) if r["asset_key"] == "pick:2027:7:LA")
    assert pick["pick_number"] is None
    assert pick["asset_kind"] == "pick"
    assert pick["received"] == "BAL"


def test_trades_franchise_map() -> None:
    assert {(r["gave"], r["received"]) for r in _of(_ST_LOUIS_TRADE)} == {("HOU", "LA"), ("LA", "HOU")}


def test_conditional_pick_without_round() -> None:
    pick = next(r for r in _of(_CONDITIONAL_TRADE) if r["asset_kind"] == "pick")
    assert pick["asset_key"] == "pick:2004:x:CLE"
    assert pick["conditional"] is True


def test_repeated_asset_dropped_and_counted() -> None:
    batch = _batch()
    assert batch.repeated == 1
    assert batch.unreadable == 0
    assert len(batch.rows) == len(fixture_rows(_FIXTURE)) - 1
    assert sum(1 for r in _of(_REPEATED_PICK_TRADE) if r["asset_key"] == "pick:2025:6:216") == 1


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


def test_rerun_replaces(engine: Engine) -> None:
    client = NflverseClient(FixtureFetcher(bodies={Files.TRADES: (TESTDATA / _FIXTURE).read_bytes()}))
    with engine.begin() as conn:
        first = ingest_trades(conn, client, _READ_AT)
        ingest_trades(conn, client, _READ_AT)
        count = conn.execute(select(func.count()).select_from(NFL_TRADES)).scalar_one()
    assert count == len(first.rows)
