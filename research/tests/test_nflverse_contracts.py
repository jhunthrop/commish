"""Contracts and their per-season cap lines (Lane 311): void years keep their prorated bonus, a player with no
gsis id is kept and counted, a rookie deal's lines add up to its value, a moved franchise stores today's code,
and a re-read replaces the tables (a changed cap number lands, nothing doubles). Real rows cut 2026-12-09."""

import io
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Final

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from sqlalchemy import Engine, func, select

from research.db.engine import make_engine
from research.db.schema import NFL_CONTRACT_YEARS, NFL_CONTRACTS
from research.db.url import sqlalchemy_url
from research.parity import databases
from research.pipeline.nflverse.client import NflverseClient, NflverseError
from research.pipeline.nflverse.config import Files
from research.pipeline.nflverse.contracts import ContractBatch, ingest_contracts, map_contracts
from research.tests.nflverse_fixtures import TESTDATA, FixtureFetcher

_READ_AT: Final = datetime(2026, 12, 9, 5, 0, tzinfo=UTC)
_FIXTURE: Final = TESTDATA / "contracts_sample.parquet"
_DATABASE: Final = "parity_test_lane311_contracts"
_LAMAR_OTC_ID: Final = 6917  # the Ravens quarterback; the fixture holds a second Lamar Jackson
_TAG_AND_EXTENSION_YEAR: Final = 2023
_PLACEHOLDER_YEARS: Final = 2  # Prescott 2031 and 2032: no cap charge, no cash
_CHANGED_SEASON: Final = 2027


def _batch() -> ContractBatch:
    return map_contracts(pq.read_table(_FIXTURE), _READ_AT)


def _client(body: bytes | None = None) -> NflverseClient:
    return NflverseClient(FixtureFetcher(bodies={Files.CONTRACTS: _FIXTURE.read_bytes() if body is None else body}))


def _contract(batch: ContractBatch, player: str, year_signed: int, years: int) -> str:
    return next(
        c.contract_id
        for c in batch.contracts
        if c.player_name == player and c.year_signed == year_signed and c.years == years
    )


def test_void_years_kept() -> None:
    batch = _batch()
    extension = _contract(batch, "Dak Prescott", 2024, 4)
    lines = {line.season: line for line in batch.years if line.contract_id == extension}
    voids = sorted(season for season, line in lines.items() if line.is_void_year)
    assert voids == [2029, 2030]
    assert all((lines[season].prorated_bonus or 0) > 0 for season in voids)
    assert lines[2028].is_void_year is False
    assert batch.skipped_lines >= _PLACEHOLDER_YEARS


def test_missing_gsis_kept_and_counted() -> None:
    batch = _batch()
    bernard = [c for c in batch.contracts if c.player_name == "Micah Bernard"]
    assert bernard
    assert all(c.player_id is None for c in bernard)
    assert batch.missing_player_id == len(bernard)


def test_cap_lines_sum() -> None:
    batch = _batch()
    rookie = next(c for c in batch.contracts if c.player_name == "Cam Ward")
    total = sum((line.cap_number for line in batch.years if line.contract_id == rookie.contract_id), Decimal(0))
    assert abs(total - rookie.value) <= 1


def test_moved_franchise_codes() -> None:
    batch = _batch()
    carr = {c.team for c in batch.contracts if c.player_name == "Derek Carr" and c.source_team == "Raiders"}
    assert carr == {"LV"}
    kerrigan = next(c for c in batch.contracts if c.player_name == "Ryan Kerrigan")
    seasons = {line.season: line.team for line in batch.years if line.contract_id.startswith(f"{kerrigan.otc_id}:")}
    assert seasons[2015] == "WAS"


def test_traded_contract_held_by_its_last_club() -> None:
    wilson = _contract(_batch(), "Russell Wilson", 2019, 4)
    assert wilson.split(":")[2] == "DEN"


def test_one_signing_year_two_contracts_get_two_ids() -> None:
    ids = {
        c.contract_id
        for c in _batch().contracts
        if c.otc_id == _LAMAR_OTC_ID and c.year_signed == _TAG_AND_EXTENSION_YEAR
    }
    assert len(ids) == len(("tag", "extension"))


def test_a_body_that_is_not_parquet_is_malformed() -> None:
    with pytest.raises(NflverseError) as raised:
        _client(b"not parquet").get_parquet("contracts", Files.CONTRACTS)
    assert raised.value.kind == "malformed"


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


def _burrow_line_changed() -> bytes:
    table = pq.read_table(_FIXTURE)
    rows = table.to_pylist()
    for row in rows:
        if row["player"] == "Joe Burrow":
            for line in row["season_history"]:
                if line["year"] == str(_CHANGED_SEASON):
                    line["cap_number"] = 50.0
    sink = io.BytesIO()
    pq.write_table(pa.Table.from_pylist(rows, schema=table.schema), sink)
    return sink.getvalue()


def test_rerun_idempotent(engine: Engine) -> None:
    with engine.begin() as conn:
        first = ingest_contracts(conn, _client(), _READ_AT)
        ingest_contracts(conn, _client(), _READ_AT)
        counts = [
            conn.execute(select(func.count()).select_from(t)).scalar_one() for t in (NFL_CONTRACTS, NFL_CONTRACT_YEARS)
        ]
    assert counts == [len(first.contracts), len(first.years)]
    with engine.begin() as conn:
        ingest_contracts(conn, _client(_burrow_line_changed()), _READ_AT)
        cap = conn.execute(
            select(NFL_CONTRACT_YEARS.c.cap_number)
            .join(NFL_CONTRACTS, NFL_CONTRACTS.c.contract_id == NFL_CONTRACT_YEARS.c.contract_id)
            .where(NFL_CONTRACTS.c.player_name == "Joe Burrow", NFL_CONTRACT_YEARS.c.season == _CHANGED_SEASON)
        ).scalar_one()
        after = conn.execute(select(func.count()).select_from(NFL_CONTRACT_YEARS)).scalar_one()
    assert cap == Decimal("50000000.00")
    assert after == len(first.years)
