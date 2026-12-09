"""Pick ownership (Lane 311): a pick traded twice ends with the last receiver and lists both trades, one traded
back ends home, a forfeited pick is gone, a compensatory pick is added and tradeable, a trade after `now` is
ignored, and the database pass reads the stored trades (the real 2024 seventh traded LA, DEN, NO)."""

import os
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Final

import pytest
from sqlalchemy import Engine, select

from research.db.engine import make_engine
from research.db.schema import NFL_PICK_OWNERSHIP
from research.db.url import sqlalchemy_url
from research.draftsim.pick_ownership import (
    COMPENSATORY,
    FORFEITED,
    OwnershipPass,
    PickMove,
    PickOwnership,
    PickRuling,
    compute_ownership,
    resolve_ownership,
)
from research.parity import databases
from research.pipeline.nflverse.client import NflverseClient
from research.pipeline.nflverse.config import Files
from research.pipeline.nflverse.trades import ingest_trades
from research.tests.nflverse_fixtures import TESTDATA, FixtureFetcher

_SEASON: Final = 2027
_NOW: Final = datetime(2026, 12, 9, 5, 0, tzinfo=UTC)
_TEAMS: Final = ("BAL", "CHI", "TEN")
_DATABASE: Final = "parity_test_lane311_ownership"
_COMP_ROUND: Final = 3
_COMP_NUMBER: Final = 100
_NUMBER: Final = 10


def _move(trade_id: int, on: date, path: str, round_: int | None = 1, number: int | None = None) -> PickMove:
    """`path` is `GAVE>RECEIVED`."""
    gave, received = path.split(">")
    return PickMove(trade_id, on, gave, received, round_, number)


def _pick(result: OwnershipPass, round_: int, original: str, comp_seq: int = 0) -> PickOwnership:
    return next(p for p in result.picks if p.round == round_ and p.original_team == original and p.comp_seq == comp_seq)


def test_every_club_starts_with_its_own_seven() -> None:
    result = resolve_ownership(_SEASON, _TEAMS, [], [], _NOW)
    assert len(result.picks) == len(_TEAMS) * 7
    assert all(p.owner_team == p.original_team and p.via_trade_ids == () for p in result.picks)


def test_pick_traded_twice() -> None:
    moves = [_move(2, date(2025, 3, 1), "CHI>BAL", 1, _NUMBER), _move(1, date(2024, 3, 1), "TEN>CHI", 1, _NUMBER)]
    result = resolve_ownership(_SEASON, _TEAMS, [], moves, _NOW)
    pick = _pick(result, 1, "TEN")
    assert pick.owner_team == "BAL"
    assert pick.via_trade_ids == ("1", "2")
    assert _pick(result, 1, "CHI").owner_team == "CHI"
    assert result.unresolved == 0


def test_pick_traded_back() -> None:
    moves = [_move(1, date(2024, 3, 1), "TEN>CHI", 1, _NUMBER), _move(2, date(2025, 3, 1), "CHI>TEN", 1, _NUMBER)]
    result = resolve_ownership(_SEASON, _TEAMS, [], moves, _NOW)
    assert _pick(result, 1, "TEN").owner_team == "TEN"
    assert _pick(result, 1, "TEN").via_trade_ids == ("1", "2")
    assert _pick(result, 1, "CHI").owner_team == "CHI"


def test_an_unnumbered_pick_is_the_givers_own_when_it_holds_both() -> None:
    moves = [_move(1, date(2024, 3, 1), "TEN>CHI"), _move(2, date(2025, 3, 1), "CHI>BAL")]
    result = resolve_ownership(_SEASON, _TEAMS, [], moves, _NOW)
    assert _pick(result, 1, "CHI").owner_team == "BAL"
    assert _pick(result, 1, "TEN").owner_team == "CHI"


def test_forfeited_pick_absent() -> None:
    rulings = [PickRuling(1, "CHI", FORFEITED, 0, None)]
    result = resolve_ownership(_SEASON, _TEAMS, rulings, [], _NOW)
    assert not any(p.round == 1 and p.original_team == "CHI" for p in result.picks)


def test_comp_pick_added_and_tradeable() -> None:
    rulings = [PickRuling(_COMP_ROUND, "BAL", COMPENSATORY, 1, _COMP_NUMBER)]
    moves = [_move(1, date(2026, 4, 1), "BAL>TEN", _COMP_ROUND, _COMP_NUMBER)]
    result = resolve_ownership(_SEASON, _TEAMS, rulings, moves, _NOW)
    assert _pick(result, _COMP_ROUND, "BAL", 1).owner_team == "TEN"
    assert _pick(result, _COMP_ROUND, "BAL").owner_team == "BAL"


def test_trade_after_now_ignored() -> None:
    result = resolve_ownership(_SEASON, _TEAMS, [], [_move(1, date(2026, 12, 10), "TEN>CHI")], _NOW)
    assert _pick(result, 1, "TEN").owner_team == "TEN"


def test_an_acquired_pick_moves_when_the_own_one_is_gone() -> None:
    moves = [
        _move(1, date(2024, 3, 1), "TEN>CHI"),
        _move(2, date(2024, 4, 1), "CHI>BAL"),
        _move(3, date(2024, 5, 1), "CHI>BAL"),
    ]
    result = resolve_ownership(_SEASON, _TEAMS, [], moves, _NOW)
    assert _pick(result, 1, "CHI").owner_team == "BAL"
    assert _pick(result, 1, "TEN").owner_team == "BAL"


def test_unplaceable_trades_are_counted() -> None:
    moves = [_move(1, date(2024, 3, 1), "TEN>CHI", None), _move(2, date(2024, 3, 1), "BAL>CHI", 1)]
    moves.append(_move(3, date(2024, 3, 2), "BAL>TEN", 1))
    result = resolve_ownership(_SEASON, _TEAMS, [], moves, _NOW)
    assert result.unresolved == 2  # noqa: PLR2004 - the unset round and BAL's second first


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


def test_stored_trades_move_the_real_seventh(engine: Engine) -> None:
    client = NflverseClient(FixtureFetcher(bodies={Files.TRADES: (TESTDATA / "trades_sample.csv").read_bytes()}))
    with engine.begin() as conn:
        ingest_trades(conn, client, _NOW)
        compute_ownership(conn, 2024, _NOW)
        row = conn.execute(
            select(NFL_PICK_OWNERSHIP).where(
                NFL_PICK_OWNERSHIP.c.pick_season == 2024,  # noqa: PLR2004
                NFL_PICK_OWNERSHIP.c.round == 7,  # noqa: PLR2004
                NFL_PICK_OWNERSHIP.c.original_team == "LA",
            )
        ).one()
    assert row.owner_team == "NO"
    assert row.via_trade_ids == ["1623", "1792"]
    assert row.pick_number == 239  # noqa: PLR2004
