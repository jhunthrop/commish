"""One CSV cell as text, a whole number or a number, with JavaScript's `Number()` reading (Lane 311).

A blank cell is NULL, never 0: a drill not run or an outcome not yet known is unknown, not zero.
"""

from research.pipeline.jscompat import js_is_finite, js_is_integer, js_number, js_trim
from research.pipeline.nflverse.csv import CsvRow


def text_cell(row: CsvRow, column: str) -> str | None:
    raw = row.get(column)
    if raw is None or js_trim(raw) == "":
        return None
    return js_trim(raw)


def number_cell(row: CsvRow, column: str) -> float | None:
    raw = text_cell(row, column)
    if raw is None:
        return None
    value = js_number(raw)
    return value if js_is_finite(value) else None


def int_cell(row: CsvRow, column: str) -> int | None:
    value = number_cell(row, column)
    return int(value) if value is not None and js_is_integer(value) else None


def flag_cell(row: CsvRow, column: str) -> bool:
    """`1`, `TRUE` or `true` is set; blank or anything else is not."""
    raw = text_cell(row, column)
    return raw is not None and raw.lower() in {"1", "true"}
