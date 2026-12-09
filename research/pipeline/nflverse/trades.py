"""EVERY NFL TRADE SINCE 2002 (Lane 311), nflverse's `trades.csv`, into `nfl_trades`.

One row per asset that moved: who gave it, who received it, and what it was. A pick is keyed by its draft,
round and number, or, for a future pick not yet numbered, its draft, round and the club that gave it (the
file never names a future pick's original club; `research.draftsim.pick_ownership` resolves which pick it
was). A conditional pick whose round was not set keys its round as `x`. A pick row that also names the player
taken with it stays a pick. Clubs are today's codes (`STL` is `LA`). The file is read whole and replaces the
table (current state); a row that repeats an asset already in its trade is counted and dropped.

The file stopped at 2026-04-17 (SOURCES.md): trades after it are not in this table.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final

from sqlalchemy import Connection

from research.db.schema import NFL_TRADES
from research.pipeline.nflverse.cells import flag_cell, int_cell, text_cell
from research.pipeline.nflverse.client import NflverseClient
from research.pipeline.nflverse.config import Files, Releases
from research.pipeline.nflverse.csv import CsvRow
from research.pipeline.nflverse.franchises import current_team_code
from research.pipeline.table_writes import replace_rows

UNSET_ROUND: Final = "x"


@dataclass(frozen=True)
class TradeBatch:
    rows: list[dict[str, object]]
    repeated: int
    unreadable: int


@dataclass(frozen=True)
class TradedAsset:
    pick_season: int | None
    pick_round: int | None
    pick_number: int | None
    pfr_id: str | None
    name: str | None


def asset_key(asset: TradedAsset, gave: str) -> str | None:
    if asset.pick_season is not None:
        round_text = UNSET_ROUND if asset.pick_round is None else str(asset.pick_round)
        return f"pick:{asset.pick_season}:{round_text}:{gave if asset.pick_number is None else asset.pick_number}"
    if asset.pfr_id is not None:
        return f"player:{asset.pfr_id}"
    if asset.name is not None:
        return f"player:name:{asset.name}"
    return None


def _row(row: CsvRow, read_at: datetime) -> dict[str, object] | None:
    trade_id, season, traded_on = int_cell(row, "trade_id"), int_cell(row, "season"), text_cell(row, "trade_date")
    gave_text, received_text = text_cell(row, "gave"), text_cell(row, "received")
    if trade_id is None or season is None or traded_on is None or gave_text is None or received_text is None:
        return None
    gave, received = current_team_code(gave_text), current_team_code(received_text)
    asset = TradedAsset(
        pick_season=int_cell(row, "pick_season"),
        pick_round=int_cell(row, "pick_round"),
        pick_number=int_cell(row, "pick_number"),
        pfr_id=text_cell(row, "pfr_id"),
        name=text_cell(row, "pfr_name"),
    )
    key = asset_key(asset, gave)
    if key is None:
        return None
    return {
        "trade_id": trade_id,
        "gave": gave,
        "received": received,
        "asset_key": key,
        "season": season,
        "trade_date": date.fromisoformat(traded_on),
        "asset_kind": "pick" if asset.pick_season is not None else "player",
        "pfr_id": asset.pfr_id,
        "player_name": asset.name,
        "pick_season": asset.pick_season,
        "pick_round": asset.pick_round,
        "pick_number": asset.pick_number,
        "conditional": flag_cell(row, "conditional"),
        "as_of": read_at,
    }


def map_trades(rows: Sequence[CsvRow], read_at: datetime) -> TradeBatch:
    kept: dict[tuple[object, ...], dict[str, object]] = {}
    repeated = unreadable = 0
    for row in rows:
        mapped = _row(row, read_at)
        if mapped is None:
            unreadable += 1
            continue
        key = (mapped["trade_id"], mapped["gave"], mapped["received"], mapped["asset_key"])
        if key in kept:
            repeated += 1
            continue
        kept[key] = mapped
    return TradeBatch(rows=list(kept.values()), repeated=repeated, unreadable=unreadable)


def ingest_trades(conn: Connection, client: NflverseClient, now: datetime) -> TradeBatch:
    batch = map_trades(client.get_csv(Releases.TRADES, Files.TRADES), now)
    replace_rows(conn, NFL_TRADES, batch.rows)
    return batch
