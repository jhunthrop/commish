"""ROUND 3 OF THE TRADE GATE: each current pick valued by the team's pick rule, sent or received, fitted on
2015 to 2020 and tested on 2021 to 2025, run once (docs/research/2026-12-09-nfl-draft-value-round3-preregistration.md).

A pass publishes the next `draftsim/gates` record with the pick rule on, round 3's m0 and no
`trade:margin` fallback. A failure publishes nothing, so round 1's record and its fallback stand. Either
way the summary carries the per-draft rates, the pick-rule values against slot values and, marked as diagnostics, the positive-sum
share and the constant-margin sweep on the test drafts.
"""

import json
import logging
import random
import statistics
from collections.abc import Sequence
from dataclasses import asdict, replace
from datetime import UTC, datetime, time
from pathlib import Path
from typing import Any, Final

from sqlalchemy import Connection

from research.draftsim.pack import read_board
from research.draftsim.prospects import draft_eve
from research.draftsim.value.build import fit_curve_from, fit_persistence_from
from research.draftsim.value.load import draft_selections, load_inputs, trades_between
from research.draftsim.value.onfield import onfield_values
from research.draftsim.value.results import latest_record, publish_record
from research.draftsim.value.target import BoardPlace
from research.draftsim.value.trade_gate import (
    LOPSIDED_SEED,
    DraftGate,
    GateLens,
    gate_draft,
    judge,
    pack_day,
    window,
)

LOG: Final = logging.getLogger(__name__)
FIT_DRAFTS: Final = tuple(range(2015, 2021))
TEST_DRAFTS: Final = tuple(range(2021, 2026))
FIRST_FIT_DRAFT: Final = FIT_DRAFTS[0]
LIVE_DRAFT: Final = TEST_DRAFTS[-1] + 1
DIAGNOSTIC_MARGINS: Final = (0, -1, -2, -3, -4, -5, -6, -8, -10)
TRADE_PIECE: Final = "trade:margin"


def board_places(conn: Connection, draft: int) -> list[BoardPlace]:
    """The class's board as read on the draft's eve (preregistration §1)."""
    eve = datetime.combine(draft_eve(draft), time.max, tzinfo=UTC)
    return [BoardPlace(p.position, p.board_rank) for p in read_board(conn, draft, eve)]


def _gate(conn: Connection, draft: int, lens: GateLens, rng: random.Random) -> DraftGate:
    inputs = load_inputs(conn, draft, pack_day(draft))
    board_lens = replace(lens, board=board_places(conn, draft))
    gate = gate_draft(inputs, trades_between(conn, *window(draft)), draft_selections(conn, draft), board_lens, rng)
    LOG.info("round 3 %s: %s trades priced, %s dropped", draft, len(gate.trades), gate.dropped)
    return gate


def _gates(conn: Connection, lens: GateLens) -> tuple[list[DraftGate], str | None]:
    """Every draft 2015 to 2025 from one generator; 2015 alone may fall away (preregistration §3)."""
    rng = random.Random(LOPSIDED_SEED)
    gates: list[DraftGate] = []
    dropped_first: str | None = None
    for draft in (*FIT_DRAFTS, *TEST_DRAFTS):
        if draft != FIRST_FIT_DRAFT:
            gates.append(_gate(conn, draft, lens, rng))
            continue
        try:
            first = _gate(conn, draft, lens, rng)
        except (KeyError, ValueError) as error:
            dropped_first = f"the {draft} pack could not be built: {error}"
            continue
        if first.trades:
            gates.append(first)
        else:
            dropped_first = f"the {draft} pack priced no trade"
    return gates, dropped_first


def diagnostics(test: Sequence[DraftGate]) -> dict[str, Any]:
    """Not a gate: the positive-sum share and a constant margin (below zero allowed) on the test drafts."""
    trades = [t for g in test for t in g.trades]
    offers = [o for g in test for o in g.offers]
    if not trades or not offers:
        return {}
    return {
        "positive_sum_share": sum(sum(t.gains) > 0 for t in trades) / len(trades),
        "constant_margin_sweep": [
            {"margin": m, "real_both_accept": sum(min(t.gains) > m for t in trades) / len(trades),
             "lopsided_declined": sum(o.gain <= m for o in offers) / len(offers)}
            for m in DIAGNOSTIC_MARGINS
        ],
    }  # fmt: skip


def _premiums(gates: Sequence[DraftGate]) -> dict[str, Any]:
    values = [p for g in gates for p in g.premiums]
    if not values:
        return {"current_picks": 0}
    return {
        "current_picks": len(values),
        "share_above_slot_value": sum(p > 0 for p in values) / len(values),
        "median_premium_points": statistics.median(values),
    }


def run_round3(conn: Connection, now: datetime, results_path: Path | None = None) -> dict[str, Any]:
    live = load_inputs(conn, LIVE_DRAFT, now)
    lens = GateLens(fit_curve_from(live.draft_picks, onfield_values(live.seasons), LIVE_DRAFT),
                    fit_persistence_from(live.games))  # fmt: skip
    gates, dropped_first = _gates(conn, lens)
    fit = frozenset(d for d in FIT_DRAFTS if any(g.draft == d for g in gates))
    result = judge(gates, fit, frozenset(TEST_DRAFTS))
    passed = result.real_passed and result.lopsided_passed
    summary: dict[str, Any] = {
        "fit_drafts": sorted(fit),
        "test_drafts": list(TEST_DRAFTS),
        "first_fit_draft_note": dropped_first,
        "trade": {k: v for k, v in asdict(result).items() if k != "overpayments"},
        "passed": passed,
        "premiums": _premiums(gates),
        "diagnostics_not_a_gate": diagnostics([g for g in gates if g.draft in TEST_DRAFTS]),
        "gates_version": None,
    }
    if passed:
        summary["gates_version"] = _publish_pass(conn, now, result.m0, result.overpayments)
    if results_path is not None:
        results_path.write_text(json.dumps(summary, indent=2, sort_keys=True, default=float) + "\n")
    return summary


def _publish_pass(conn: Connection, now: datetime, m0: float, overpayments: Any) -> int:
    previous = latest_record(conn)
    if previous is None:
        raise ValueError("no round 1 gates record (draftsim/gates) to carry the value gate's outcome forward.")
    record = replace(
        previous,
        m0=m0,
        overpayments=overpayments,
        fallbacks=tuple(f for f in previous.fallbacks if f.piece != TRADE_PIECE),
        pick_rule=True,
    )
    return publish_record(conn, record, now, "lane 312 gates round 3, the pick rule, preregistration 2026-12-09")
