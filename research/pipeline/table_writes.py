"""Whole-table writes for current-state tables (Lane 311): a full replace for a file that is read whole, and an
upsert for one keyed by a natural key. Both chunk under the bound-parameter cap."""

from collections.abc import Mapping, Sequence

from sqlalchemy import Connection, Table, delete
from sqlalchemy.dialects.postgresql import insert

from research.pipeline.observations import rows_per_statement


def _chunks(rows: Sequence[Mapping[str, object]]) -> list[list[Mapping[str, object]]]:
    per_statement = rows_per_statement(max((len(row) for row in rows), default=1))
    return [list(rows[start : start + per_statement]) for start in range(0, len(rows), per_statement)]


def insert_rows(conn: Connection, table: Table, rows: Sequence[Mapping[str, object]]) -> int:
    """A plain chunked INSERT; a duplicate key is an error."""
    for chunk in _chunks(rows):
        conn.execute(insert(table).values(chunk))
    return len(rows)


def replace_rows(conn: Connection, table: Table, rows: Sequence[Mapping[str, object]]) -> int:
    """The table becomes exactly `rows`: what the source no longer lists is gone (in the caller's transaction)."""
    conn.execute(delete(table))
    return insert_rows(conn, table, rows)


def upsert_rows(conn: Connection, table: Table, rows: Sequence[Mapping[str, object]]) -> int:
    """INSERT, or on the primary key's conflict rewrite every other column the row carries."""
    keys = [column.name for column in table.primary_key.columns]
    for chunk in _chunks(rows):
        statement = insert(table).values(chunk)
        updated = {name: statement.excluded[name] for name in chunk[0] if name not in keys}
        conn.execute(statement.on_conflict_do_update(index_elements=keys, set_=updated))
    return len(rows)
