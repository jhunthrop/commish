"""EVERY NFL CONTRACT AND ITS CAP LINE PER SEASON (Lane 311), nflverse's OverTheCap-sourced
`historical_contracts.parquet`, into `nfl_contracts` and `nfl_contract_years`.

One row per contract. The per-season lines (`season_history`) are the PLAYER's, identical on each of his
contract rows, so each line goes to the contract in force that season: the latest signed at or before it,
with the same club first, the longest and largest first. A line before any of his contracts is skipped and
counted. Money arrives in millions and is stored in dollars to the cent.

A void year (the source has no marker) is a line with a cap charge and prorated bonus but no cash paid: the
bonus that becomes dead money when the contract voids. A line with neither a cap charge nor cash (placeholder
years past a contract) is skipped and counted. A contract with no gsis id is kept with a NULL `player_id`
and counted. Both tables are current state: each pass replaces them with the file as it stands.
"""

import functools
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Final

import pyarrow as pa
from sqlalchemy import Connection

from research.db.schema import NFL_CONTRACT_YEARS, NFL_CONTRACTS
from research.pipeline.nflverse.client import NflverseClient
from research.pipeline.nflverse.config import Files, Releases
from research.pipeline.nflverse.franchises import team_code_for_name
from research.pipeline.table_writes import insert_rows, replace_rows

_MILLION: Final = Decimal(1_000_000)
_CENT: Final = Decimal("0.01")
_TOTAL_LINE: Final = "Total"
_HISTORY_COLUMNS: Final = ("season_history", "contract_history")

type Record = Mapping[str, object]


@dataclass(frozen=True)
class ContractRow:
    contract_id: str
    player_id: str | None
    otc_id: int
    player_name: str
    position: str
    team: str
    source_team: str
    year_signed: int | None
    years: int
    value: Decimal
    apy: Decimal
    guaranteed: Decimal
    is_active: bool
    contract_type: str | None
    status: str | None
    draft_year: int | None
    draft_overall: int | None
    as_of: datetime


@dataclass(frozen=True)
class ContractYearRow:
    contract_id: str
    season: int
    team: str
    base_salary: Decimal | None
    prorated_bonus: Decimal | None
    roster_bonus: Decimal | None
    option_bonus: Decimal | None
    guaranteed_salary: Decimal | None
    cap_number: Decimal
    cap_percent: float | None
    cash_paid: Decimal | None
    is_void_year: bool
    as_of: datetime


@dataclass(frozen=True)
class ContractBatch:
    contracts: list[ContractRow]
    years: list[ContractYearRow]
    missing_player_id: int
    skipped_lines: int


def dollars(millions: object) -> Decimal | None:
    """The source's millions as dollars to the cent; NULL stays NULL."""
    if millions is None:
        return None
    if not isinstance(millions, int | float):
        raise TypeError(f"a money figure must be a number, got {millions!r}")
    return (Decimal(str(millions)) * _MILLION).quantize(_CENT)


def _money(record: Record, column: str) -> Decimal:
    value = dollars(record.get(column))
    return Decimal("0.00") if value is None else value


def _int_or_none(value: object) -> int | None:
    return value if isinstance(value, int) and value > 0 else None


def _text_or_none(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _record_key(record: Record) -> tuple[object, ...]:
    return tuple(value for name, value in record.items() if name not in _HISTORY_COLUMNS)


@dataclass(frozen=True)
class _Contract:
    row: ContractRow
    record: Record


def _contract_order(a: Record, b: Record) -> int:
    """Within one player, club and signing year: the longest, then the largest, first."""
    for column in ("years", "value", "guaranteed", "apy"):
        left, right = a.get(column) or 0, b.get(column) or 0
        if left != right:
            return -1 if left > right else 1  # type: ignore[operator]
    return 0


def _history_match(record: Record) -> Record | None:
    history = record.get("contract_history")
    if not isinstance(history, list):
        return None
    for entry in history:
        if (
            entry.get("year_signed") == record.get("year_signed")
            and entry.get("yrs") == record.get("years")
            and entry.get("total") == record.get("value")
        ):
            return dict(entry)
    return None


def _contracts_of(records: Sequence[Record], read_at: datetime) -> list[_Contract]:
    groups: dict[tuple[int, int, str], list[Record]] = defaultdict(list)
    for record in records:
        team = team_code_for_name(str(record["team"]))
        groups[(int(str(record["otc_id"])), int(str(record.get("year_signed") or 0)), team)].append(record)
    contracts: list[_Contract] = []
    for (otc_id, year_signed, team), members in sorted(groups.items()):
        for ordinal, record in enumerate(sorted(members, key=functools.cmp_to_key(_contract_order)), start=1):
            history = _history_match(record)
            contracts.append(
                _Contract(
                    row=ContractRow(
                        contract_id=f"{otc_id}:{year_signed}:{team}:{ordinal}",
                        player_id=_text_or_none(record.get("gsis_id")),
                        otc_id=otc_id,
                        player_name=str(record["player"]).strip(),
                        position=str(record.get("position") or "").strip(),
                        team=team,
                        source_team=str(record["team"]).strip(),
                        year_signed=year_signed or None,
                        years=int(str(record.get("years") or 0)),
                        value=_money(record, "value"),
                        apy=_money(record, "apy"),
                        guaranteed=_money(record, "guaranteed"),
                        is_active=bool(record.get("is_active")),
                        contract_type=None if history is None else _text_or_none(history.get("contract_type")),
                        status=None if history is None else _text_or_none(history.get("status")),
                        draft_year=_int_or_none(record.get("draft_year")),
                        draft_overall=_int_or_none(record.get("draft_overall")),
                        as_of=read_at,
                    ),
                    record=record,
                )
            )
    return contracts


def _in_force(contracts: Sequence[_Contract], season: int, team: str | None) -> _Contract | None:
    signed = [c for c in contracts if c.row.year_signed is not None and c.row.year_signed <= season]
    if not signed:
        return None
    same_club = [c for c in signed if c.row.team == team]
    pool = same_club or signed
    return max(pool, key=lambda c: (c.row.year_signed or 0, c.row.years, c.row.value))


def is_void_line(line: Record) -> bool:
    """A cap charge of prorated bonus with no cash paid: a season the contract voids before."""
    cash = line.get("cash_paid")
    prorated = line.get("prorated_bonus") or 0
    cap = line.get("cap_number") or 0
    return cash == 0 and prorated > 0 and cap > 0  # type: ignore[operator]


def _counts(line: Record) -> bool:
    cap = line.get("cap_number")
    return cap is not None and (cap != 0 or (line.get("cash_paid") or 0) != 0)


def _player_lines(contracts: Sequence[_Contract], read_at: datetime) -> tuple[list[ContractYearRow], int]:
    history = contracts[0].record.get("season_history")
    lines = [dict(line) for line in history] if isinstance(history, list) else []
    rows: list[ContractYearRow] = []
    skipped = 0
    for line in lines:
        year, source_team = line.get("year"), _text_or_none(line.get("team"))
        if source_team == _TOTAL_LINE or not isinstance(year, str) or not year.strip().isdigit():
            continue
        season = int(year)
        team = None if source_team is None else team_code_for_name(source_team)
        contract = _in_force(contracts, season, team)
        if contract is None or not _counts(line):
            skipped += 1
            continue
        rows.append(
            ContractYearRow(
                contract_id=contract.row.contract_id,
                season=season,
                team=contract.row.team if team is None else team,
                base_salary=dollars(line.get("base_salary")),
                prorated_bonus=dollars(line.get("prorated_bonus")),
                roster_bonus=dollars(line.get("roster_bonus")),
                option_bonus=dollars(line.get("option_bonus")),
                guaranteed_salary=dollars(line.get("guaranteed_salary")),
                cap_number=_money(line, "cap_number"),
                cap_percent=_float_or_none(line.get("cap_percent")),
                cash_paid=dollars(line.get("cash_paid")),
                is_void_year=is_void_line(line),
                as_of=read_at,
            )
        )
    return rows, skipped


def _float_or_none(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) else None


def map_contracts(table: pa.Table, read_at: datetime) -> ContractBatch:
    unique: dict[tuple[object, ...], Record] = {}
    for record in table.to_pylist():
        unique.setdefault(_record_key(record), record)
    by_player: dict[int, list[Record]] = defaultdict(list)
    for record in unique.values():
        by_player[int(str(record["otc_id"]))].append(record)
    contracts: list[ContractRow] = []
    years: list[ContractYearRow] = []
    skipped = 0
    for otc_id in sorted(by_player):
        mine = _contracts_of(by_player[otc_id], read_at)
        contracts.extend(contract.row for contract in mine)
        lines, dropped = _player_lines(mine, read_at)
        years.extend(lines)
        skipped += dropped
    missing = sum(1 for contract in contracts if contract.player_id is None)
    return ContractBatch(contracts=contracts, years=years, missing_player_id=missing, skipped_lines=skipped)


def record_contracts(conn: Connection, batch: ContractBatch) -> None:
    """Replaces both tables with the batch (the years go with their contracts, by the cascade)."""
    replace_rows(conn, NFL_CONTRACTS, [vars(row) for row in batch.contracts])
    insert_rows(conn, NFL_CONTRACT_YEARS, [vars(row) for row in batch.years])


def ingest_contracts(conn: Connection, client: NflverseClient, now: datetime) -> ContractBatch:
    batch = map_contracts(client.get_parquet(Releases.CONTRACTS, Files.CONTRACTS), now)
    record_contracts(conn, batch)
    return batch
