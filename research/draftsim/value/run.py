"""THE TWO TASKS OF PHASES 2 AND 3: the gates (a research round) and the pack (the nightly job).

`run_gates` runs every gate of the preregistration and records the outcome as the `draftsim/gates`
artifact; `run_pack` builds the pack from the store and that record, validates it, publishes it to the
run store and `model_artifacts`, and returns its summary.
"""

import json
import logging
import random
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from sqlalchemy import Connection

from research.draftsim.draft_order import DraftOrder
from research.draftsim.pack import (
    OrderPick,
    PackError,
    PackSources,
    PackStore,
    PackSummary,
    build_from,
    pack_schema_path,
    publish_pack,
    read_board,
    read_future_owners,
    summarize,
    validate_pack,
)
from research.draftsim.value.build import fit_curve_from, fit_persistence_from, fit_values
from research.draftsim.value.load import draft_selections, load_inputs, trades_between
from research.draftsim.value.onfield import load_player_seasons, onfield_values
from research.draftsim.value.projection import TRAIN_TARGETS, pairs, value_gate
from research.draftsim.value.results import (
    latest_record,
    publish_record,
    record_from,
)
from research.draftsim.value.trade_gate import (
    GATE_DRAFTS,
    LOPSIDED_SEED,
    DraftGate,
    GateLens,
    gate_draft,
    judge,
    pack_day,
    round_one_split,
    window,
)
from research.draftsim.value.trade_terms import latest_terms

LOG: Final = logging.getLogger(__name__)
LAST_GATE_SEASON: Final = 2025


OrderReader = Callable[[Connection, int, datetime], DraftOrder]


def run_gates(conn: Connection, now: datetime, results_path: Path | None = None) -> dict[str, Any]:
    """Every preregistered gate; the record is published as the next `draftsim/gates` version."""
    values = onfield_values(load_player_seasons(conn, LAST_GATE_SEASON))
    value_gates = value_gate(pairs(values, TRAIN_TARGETS))
    for gate in value_gates.values():
        LOG.info("value gate %s: %s", gate.position, "pass" if gate.passed else "FAIL")
    live = load_inputs(conn, LAST_GATE_SEASON + 1, now)
    curve = fit_curve_from(live.draft_picks, onfield_values(live.seasons), live.draft_year)
    persistence = fit_persistence_from(live.games)
    rng = random.Random(LOPSIDED_SEED)
    drafts: list[DraftGate] = []
    for draft in GATE_DRAFTS:
        inputs = load_inputs(conn, draft, pack_day(draft))
        trades_in_window = trades_between(conn, *window(draft))
        drafts.append(
            gate_draft(inputs, trades_in_window, draft_selections(conn, draft), GateLens(curve, persistence), rng)
        )
        LOG.info("trade gate %s: %s trades priced, %s dropped", draft, len(drafts[-1].trades), drafts[-1].dropped)
    trades = judge(drafts, *round_one_split(drafts))
    record = record_from(value_gates, trades)
    version = publish_record(conn, record, now, "lane 312 gates, preregistration 2026-12-09")
    latest_fits = fit_values(live, curve=curve, persistence=persistence)
    summary = {
        "gates_version": version,
        "value": {pos: asdict(g) for pos, g in value_gates.items()},
        "trade": {k: v for k, v in asdict(trades).items() if k != "overpayments"},
        "record": record.payload(),
        "fits": latest_fits.payload(),
    }
    if results_path is not None:
        results_path.write_text(json.dumps(summary, indent=2, sort_keys=True, default=float) + "\n")
    return summary


def _order(reader: OrderReader, conn: Connection, draft_year: int, now: datetime) -> tuple[list[OrderPick], bool]:
    order = reader(conn, draft_year, now)
    picks = [
        OrderPick(
            p.overall,
            p.round,
            p.pick_in_round,
            p.original_team,
            p.owner_team,
            p.comp,
            p.tie_broken_by,
        )
        for p in order.picks
    ]
    return picks, bool(order.final)


def run_pack(
    conn: Connection, store: PackStore, draft_year: int, now: datetime, order_reader: OrderReader
) -> PackSummary:
    """Build, validate and publish one pack; nothing is written when any check fails."""
    record = latest_record(conn)
    if record is None:
        raise PackError("no gates record (draftsim/gates) is published; run `--task gates` first.")
    board = read_board(conn, draft_year, now)
    if not board:
        raise PackError(
            f"the {draft_year} class has no prospect board on {now.date().isoformat()}, and a pack needs at least "
            "one prospect: ingest a board (python -m research.draftsim --task boards) before building its pack."
        )
    order, final = _order(order_reader, conn, draft_year, now)
    terms = latest_terms(conn)
    if terms is None:
        LOG.warning("no trade terms (draftsim/trade-terms) are published: the pack carries none")
    sources = PackSources(order, final, read_future_owners(conn, draft_year), board, record, terms)
    pack, fits = build_from(load_inputs(conn, draft_year, now), sources, now)
    validate_pack(pack, pack_schema_path())
    publish_pack(conn, store, pack, fits)
    summary = summarize(pack)
    LOG.info("%s", summary.line())
    return summary
