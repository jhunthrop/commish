"""The league cap and the rookie scale, derived (Lane 311): the cap comes back from lines at 10% and 5% of it,
the fitted scale never rises with the slot, a slot with no contract lies between its neighbours, and the
database passes write both tables from stored contract lines."""

import itertools
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Final

import pytest
from sqlalchemy import Engine, insert, select

from research.db.engine import make_engine
from research.db.schema import NFL_CAP_LEAGUE, NFL_CONTRACT_YEARS, NFL_CONTRACTS, NFL_ROOKIE_SCALE
from research.db.url import sqlalchemy_url
from research.draftsim.cap_league import MIN_LINES, derive_league_cap, league_cap_from_lines
from research.draftsim.rookie_scale import SlotObservation, fit_rookie_scale, fit_slots, non_increasing

_CAP: Final = Decimal("255400000")
_WITHIN: Final = Decimal("50000")
_SEASON: Final = 2023
_DRAFT: Final = 2025
_AT: Final = datetime(2026, 12, 9, 5, 0, tzinfo=UTC)
_DATABASE: Final = "parity_test_lane311_cap"
_GAP: Final = 17
_SLOTS: Final = 20


def _lines(season: int) -> list[tuple[int, Decimal, float]]:
    shares = [0.10, 0.05, 0.10, 0.05, 0.10, 0.05, 0.004]  # the last is under the floor and ignored
    return [(season, (_CAP * Decimal(str(share))).quantize(Decimal(1)), share) for share in shares]


def test_league_cap_from_lines() -> None:
    caps = league_cap_from_lines(_lines(_SEASON))
    cap, used = caps[_SEASON]
    assert abs(cap - _CAP) <= _WITHIN
    assert used == MIN_LINES + 1


def test_a_season_with_too_few_lines_is_not_derived() -> None:
    assert league_cap_from_lines(_lines(_SEASON)[:2]) == {}


def _observation(overall: int) -> SlotObservation:
    year_one = Decimal(9_000_000 - 150_000 * overall)
    return SlotObservation(year_one * 5, (year_one, year_one * 2, year_one * 3, year_one * 4))


def test_rookie_scale_monotone() -> None:
    observed = {overall: _observation(overall) for overall in range(1, _SLOTS + 1)}
    bumped = _observation(10)
    observed[11] = SlotObservation(bumped.four_year_total + 1000, (bumped.caps[0] + 1000, *bumped.caps[1:]))
    slots = fit_slots(_DRAFT, observed, _SLOTS)
    year_one = [slot.caps[0] for slot in slots]
    assert all(later <= earlier for earlier, later in itertools.pairwise(year_one))
    assert next(slot for slot in slots if slot.overall == 11).fitted  # noqa: PLR2004 - the bumped slot
    assert not next(slot for slot in slots if slot.overall == 1).fitted


def test_rookie_scale_gap_filled() -> None:
    observed = {overall: _observation(overall) for overall in range(1, _SLOTS + 1) if overall != _GAP}
    slots = {slot.overall: slot for slot in fit_slots(_DRAFT, observed, _SLOTS)}
    gap = slots[_GAP]
    assert gap.fitted
    assert slots[_GAP + 1].caps[0] < gap.caps[0] < slots[_GAP - 1].caps[0]


def test_non_increasing_pools_violators() -> None:
    assert non_increasing([Decimal(5), Decimal(3), Decimal(4), Decimal(1)]) == [
        Decimal(5),
        Decimal("3.5"),
        Decimal("3.5"),
        Decimal(1),
    ]


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    if "PARITY_DATABASE_URL" not in os.environ:
        pytest.skip("needs a Postgres for scratch databases")
    from research.parity import databases  # noqa: PLC0415 - only the database tests need it

    built = make_engine(sqlalchemy_url(databases.build_with_alembic(_DATABASE)))
    try:
        yield built
    finally:
        built.dispose()
        databases.drop(_DATABASE)


def _contract(overall: int) -> dict[str, object]:
    observation = _observation(overall)
    return {
        "contract_id": f"{overall}:{_DRAFT}:TEN:1",
        "player_id": None,
        "otc_id": overall,
        "player_name": f"Rookie {overall}",
        "position": "WR",
        "team": "TEN",
        "source_team": "Titans",
        "year_signed": _DRAFT,
        "years": 4,
        "value": observation.four_year_total,
        "apy": observation.four_year_total / 4,
        "guaranteed": observation.four_year_total,
        "is_active": True,
        "contract_type": "Drafted",
        "status": "Active",
        "draft_year": _DRAFT,
        "draft_overall": overall,
        "as_of": _AT,
    }


def _years(overall: int) -> list[dict[str, object]]:
    caps = _observation(overall).caps
    return [
        {
            "contract_id": f"{overall}:{_DRAFT}:TEN:1",
            "season": _DRAFT + year,
            "team": "TEN",
            "cap_number": caps[year],
            "cap_percent": float(caps[year] / _CAP),
            "is_void_year": False,
            "as_of": _AT,
        }
        for year in range(4)
    ]


def test_the_passes_write_both_tables(engine: Engine) -> None:
    slots = [overall for overall in range(1, _SLOTS + 1) if overall != _GAP]
    with engine.begin() as conn:
        conn.execute(insert(NFL_CONTRACTS), [_contract(overall) for overall in slots])
        conn.execute(insert(NFL_CONTRACT_YEARS), [line for overall in slots for line in _years(overall)])
        caps = derive_league_cap(conn)
        fitted = fit_rookie_scale(conn, _DRAFT)
        stored_caps = conn.execute(select(NFL_CAP_LEAGUE.c.season)).scalars().all()
        stored_gap = conn.execute(
            select(NFL_ROOKIE_SCALE.c.fitted).where(
                NFL_ROOKIE_SCALE.c.draft_year == _DRAFT, NFL_ROOKIE_SCALE.c.overall == _GAP
            )
        ).scalar_one()
    assert set(stored_caps) == set(caps)
    assert all(abs(cap - _CAP) <= _WITHIN for cap in caps.values())
    assert len(fitted) == _SLOTS
    assert stored_gap is True
