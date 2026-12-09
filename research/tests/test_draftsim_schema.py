"""The mock draft's tables (revision 0028, Lane 311): every table takes one row and gives it back, and the
revision's downgrade removes them all. Against Postgres."""

import os
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Final

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Table, insert, inspect, select

from research.db.engine import make_engine
from research.db.schema import (
    NFL_CAP_LEAGUE,
    NFL_COMBINE,
    NFL_CONTRACT_YEARS,
    NFL_CONTRACTS,
    NFL_DRAFT_OUTCOMES,
    NFL_PICK_OWNERSHIP,
    NFL_PICK_RULINGS,
    NFL_ROOKIE_SCALE,
    NFL_TRADES,
    PROSPECT_BOARD_RANKS,
    PROSPECTS,
)
from research.db.url import sqlalchemy_url
from research.parity import databases

_DATABASE: Final = "parity_test_lane311_schema"
# The revision before 0028 (the draftsim tables); later revisions sit on top, so the downgrade names it.
BEFORE_DRAFTSIM: Final = "0026"
_AT: Final = datetime(2026, 12, 9, 5, 0, tzinfo=UTC)

_ROWS: Final[list[tuple[Table, dict[str, object]]]] = [
    (
        NFL_CONTRACTS,
        {
            "contract_id": "8741:2023:CIN:1",
            "player_id": "00-0036442",
            "otc_id": 8741,
            "player_name": "Joe Burrow",
            "position": "QB",
            "team": "CIN",
            "source_team": "Bengals",
            "year_signed": 2023,
            "years": 5,
            "value": Decimal("275000000.00"),
            "apy": Decimal("55000000.00"),
            "guaranteed": Decimal("146510000.00"),
            "is_active": True,
            "contract_type": "Extension",
            "status": "Active",
            "draft_year": 2020,
            "draft_overall": 1,
            "as_of": _AT,
        },
    ),
    (
        NFL_CONTRACT_YEARS,
        {
            "contract_id": "8741:2023:CIN:1",
            "season": 2027,
            "team": "CIN",
            "base_salary": Decimal("27250000.00"),
            "prorated_bonus": Decimal("10349784.00"),
            "roster_bonus": Decimal("0.00"),
            "option_bonus": Decimal("17000000.00"),
            "guaranteed_salary": Decimal("18300000.00"),
            "cap_number": Decimal("54599784.00"),
            "cap_percent": 0.163,
            "cash_paid": Decimal("37250000.00"),
            "is_void_year": False,
            "as_of": _AT,
        },
    ),
    (NFL_CAP_LEAGUE, {"season": 2026, "cap": Decimal("301200000.00"), "derived": True, "source": "x", "clubs": 9}),
    (
        NFL_ROOKIE_SCALE,
        {
            "draft_year": 2025,
            "overall": 1,
            "four_year_total": Decimal("48839604.00"),
            "year_one_cap": Decimal("8000000.00"),
            "year_two_cap": Decimal("10000000.00"),
            "year_three_cap": Decimal("12000000.00"),
            "year_four_cap": Decimal("14000000.00"),
            "fitted": False,
        },
    ),
    (
        NFL_DRAFT_OUTCOMES,
        {
            "season": 2025,
            "pick": 1,
            "round": 1,
            "team": "TEN",
            "player_name": "Cam Ward",
            "position": "QB",
            "college": "Miami",
            "pfr_player_id": "WardCa00",
            "cfb_player_id": "cameron-ward-1",
            "player_id": "00-0040676",
            "w_av": 7,
            "car_av": None,
            "dr_av": 7,
            "games": 28,
            "seasons_started": 2,
            "probowls": 0,
            "allpro": 0,
            "read_at": _AT,
        },
    ),
    (
        NFL_COMBINE,
        {
            "combine_id": "pfr:WardCa00",
            "season": 2025,
            "pfr_id": "WardCa00",
            "cfb_id": None,
            "player_name": "Cam Ward",
            "position": "QB",
            "school": "Miami",
            "draft_team": "TEN",
            "draft_overall": 1,
            "ht_in": 74,
            "wt": 219,
            "forty": None,
            "bench": None,
            "vertical": None,
            "broad_jump": None,
            "cone": None,
            "shuttle": None,
            "as_of": _AT,
        },
    ),
    (
        NFL_TRADES,
        {
            "trade_id": 1901,
            "gave": "LA",
            "received": "BAL",
            "asset_key": "pick:2027:7:LA",
            "season": 2024,
            "trade_date": date(2024, 11, 5),
            "asset_kind": "pick",
            "pfr_id": None,
            "player_name": None,
            "pick_season": 2027,
            "pick_round": 7,
            "pick_number": None,
            "conditional": False,
            "as_of": _AT,
        },
    ),
    (
        NFL_PICK_RULINGS,
        {
            "season": 2027,
            "round": 3,
            "team": "BAL",
            "kind": "compensatory",
            "seq": 1,
            "pick_number": 100,
            "source_url": "https://example.org/ruling",
        },
    ),
    (
        NFL_PICK_OWNERSHIP,
        {
            "pick_season": 2027,
            "round": 7,
            "original_team": "LA",
            "comp_seq": 0,
            "owner_team": "BAL",
            "pick_number": None,
            "via_trade_ids": ["1901"],
            "computed_at": _AT,
        },
    ),
    (
        PROSPECTS,
        {
            "prospect_id": "cfbd:4688380",
            "name": "Cam Ward",
            "position": "QB",
            "source_position": "Quarterback",
            "school": "Miami",
            "class_year": None,
            "cfb_player_id": "4688380",
            "draft_year": 2025,
            "as_of": _AT,
        },
    ),
    (
        PROSPECT_BOARD_RANKS,
        {
            "source": "cfbd_predraft",
            "prospect_id": "cfbd:4688380",
            "read_on": date(2025, 4, 23),
            "rank": 8,
            "position_rank": 1,
            "grade": 92.0,
        },
    ),
]


@pytest.mark.skipif("PARITY_DATABASE_URL" not in os.environ, reason="needs a Postgres for scratch databases")
def test_draftsim_tables_round_trip() -> None:
    url = databases.build_with_alembic(_DATABASE)
    engine = make_engine(sqlalchemy_url(url))
    try:
        with engine.begin() as conn:
            for table, row in _ROWS:
                conn.execute(insert(table).values(row))
            for table, row in _ROWS:
                read = conn.execute(select(*(table.c[name] for name in row))).mappings().one()
                assert dict(read) == row, table.name
        config = Config(str(databases.RESEARCH_ROOT / "alembic.ini"))
        config.attributes["url"] = sqlalchemy_url(url)
        command.downgrade(config, BEFORE_DRAFTSIM)
        with engine.connect() as conn:
            remaining = set(inspect(conn).get_table_names(schema="research"))
        assert remaining.isdisjoint({table.name for table, _ in _ROWS})
    finally:
        engine.dispose()
        databases.drop(_DATABASE)
