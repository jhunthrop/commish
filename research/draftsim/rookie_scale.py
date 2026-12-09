"""THE ROOKIE SCALE PER DRAFT SLOT, FITTED FROM THE SIGNED ROOKIE CONTRACTS (Lane 311), into `nfl_rookie_scale`.

A slot's observation is its pick's first contract (signed in his draft year) with all four of its first cap
lines. The scale falls with the slot, so each year's cap and the four-year total are made non-increasing by
isotonic regression (pool adjacent violators), and a slot with no observation is interpolated between its
neighbours (`fitted`). A slot the regression moved by more than a dollar is `fitted` too. The last slot is
the draft's last pick when its outcomes are stored, else the last signed slot.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from sqlalchemy import Connection, delete, func, select

from research.db.schema import NFL_CONTRACT_YEARS, NFL_CONTRACTS, NFL_DRAFT_OUTCOMES, NFL_ROOKIE_SCALE
from research.pipeline.table_writes import insert_rows

ROOKIE_YEARS: Final = 4
DRAFTED_TYPE: Final = "Drafted"
_CENT: Final = Decimal("0.01")
_TOLERANCE: Final = Decimal(1)


@dataclass(frozen=True)
class SlotObservation:
    four_year_total: Decimal
    caps: tuple[Decimal, Decimal, Decimal, Decimal]


@dataclass(frozen=True)
class RookieSlot:
    draft_year: int
    overall: int
    four_year_total: Decimal
    caps: tuple[Decimal, Decimal, Decimal, Decimal]
    fitted: bool


def non_increasing(values: Sequence[Decimal]) -> list[Decimal]:
    """The least-squares non-increasing fit (pool adjacent violators)."""
    blocks: list[tuple[Decimal, int]] = []
    for value in values:
        blocks.append((value, 1))
        while len(blocks) > 1 and blocks[-2][0] < blocks[-1][0]:
            (upper, upper_n), (lower, lower_n) = blocks[-2], blocks[-1]
            blocks[-2:] = [((upper * upper_n + lower * lower_n) / (upper_n + lower_n), upper_n + lower_n)]
    return [value for value, n in blocks for _ in range(n)]


def _interpolate(known: Mapping[int, Decimal], last_overall: int) -> dict[int, Decimal]:
    slots = sorted(known)
    filled: dict[int, Decimal] = {}
    for overall in range(1, last_overall + 1):
        if overall in known:
            filled[overall] = known[overall]
            continue
        below = max((s for s in slots if s < overall), default=None)
        above = min((s for s in slots if s > overall), default=None)
        if below is None or above is None:
            nearest = below if below is not None else above
            if nearest is None:
                raise ValueError("no observed slot to fill from")
            filled[overall] = known[nearest]
            continue
        share = Decimal(overall - below) / Decimal(above - below)
        filled[overall] = known[below] + (known[above] - known[below]) * share
    return filled


def _fit_column(observed: Mapping[int, Decimal], last_overall: int) -> tuple[dict[int, Decimal], set[int]]:
    slots = sorted(observed)
    smoothed = dict(zip(slots, non_increasing([observed[s] for s in slots]), strict=True))
    moved = {s for s in slots if abs(smoothed[s] - observed[s]) > _TOLERANCE}
    return {s: v.quantize(_CENT) for s, v in _interpolate(smoothed, last_overall).items()}, moved


def fit_slots(draft_year: int, observed: Mapping[int, SlotObservation], last_overall: int) -> list[RookieSlot]:
    """Every slot 1..last_overall, from the slots with a signed contract."""
    if not observed:
        return []
    totals, moved = _fit_column({s: o.four_year_total for s, o in observed.items()}, last_overall)
    columns = []
    for year in range(ROOKIE_YEARS):
        column, column_moved = _fit_column({s: o.caps[year] for s, o in observed.items()}, last_overall)
        columns.append(column)
        moved |= column_moved
    return [
        RookieSlot(
            draft_year=draft_year,
            overall=overall,
            four_year_total=totals[overall],
            caps=(columns[0][overall], columns[1][overall], columns[2][overall], columns[3][overall]),
            fitted=overall not in observed or overall in moved,
        )
        for overall in range(1, last_overall + 1)
    ]


def _observations(conn: Connection, draft_year: int) -> dict[int, SlotObservation]:
    contracts = conn.execute(
        select(NFL_CONTRACTS.c.contract_id, NFL_CONTRACTS.c.draft_overall, NFL_CONTRACTS.c.value)
        .where(
            NFL_CONTRACTS.c.year_signed == draft_year,
            NFL_CONTRACTS.c.draft_year == draft_year,
            NFL_CONTRACTS.c.draft_overall.is_not(None),
        )
        .order_by(
            NFL_CONTRACTS.c.draft_overall,
            (NFL_CONTRACTS.c.contract_type == DRAFTED_TYPE).desc().nulls_last(),
            NFL_CONTRACTS.c.years.desc(),
        )
    ).all()
    first: dict[int, tuple[str, Decimal]] = {}
    for row in contracts:
        first.setdefault(int(row.draft_overall), (str(row.contract_id), Decimal(row.value)))
    lines = conn.execute(
        select(NFL_CONTRACT_YEARS.c.contract_id, NFL_CONTRACT_YEARS.c.season, NFL_CONTRACT_YEARS.c.cap_number).where(
            NFL_CONTRACT_YEARS.c.contract_id.in_([contract_id for contract_id, _ in first.values()]),
            NFL_CONTRACT_YEARS.c.season.between(draft_year, draft_year + ROOKIE_YEARS - 1),
        )
    ).all()
    caps: dict[str, dict[int, Decimal]] = {}
    for line in lines:
        caps.setdefault(str(line.contract_id), {})[int(line.season)] = Decimal(line.cap_number)
    observed: dict[int, SlotObservation] = {}
    for overall, (contract_id, value) in first.items():
        by_season = caps.get(contract_id, {})
        seasons = [draft_year + year for year in range(ROOKIE_YEARS)]
        if all(season in by_season for season in seasons):
            four = tuple(by_season[season] for season in seasons)
            observed[overall] = SlotObservation(value, (four[0], four[1], four[2], four[3]))
    return observed


def _last_overall(conn: Connection, draft_year: int, observed: Mapping[int, SlotObservation]) -> int:
    stored = conn.execute(
        select(func.max(NFL_DRAFT_OUTCOMES.c.pick)).where(NFL_DRAFT_OUTCOMES.c.season == draft_year)
    ).scalar_one()
    return int(stored) if stored is not None else max(observed, default=0)


def fit_rookie_scale(conn: Connection, draft_year: int) -> list[RookieSlot]:
    observed = _observations(conn, draft_year)
    slots = fit_slots(draft_year, observed, _last_overall(conn, draft_year, observed))
    conn.execute(delete(NFL_ROOKIE_SCALE).where(NFL_ROOKIE_SCALE.c.draft_year == draft_year))
    insert_rows(
        conn,
        NFL_ROOKIE_SCALE,
        [
            {
                "draft_year": slot.draft_year,
                "overall": slot.overall,
                "four_year_total": slot.four_year_total,
                "year_one_cap": slot.caps[0],
                "year_two_cap": slot.caps[1],
                "year_three_cap": slot.caps[2],
                "year_four_cap": slot.caps[3],
                "fitted": slot.fitted,
            }
            for slot in slots
        ],
    )
    return slots
