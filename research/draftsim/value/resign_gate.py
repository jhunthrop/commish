"""THE RE-SIGN GATE, ROUND 2, RUN ONCE (Lane 320, round 2 preregistration sections 3 to 6 and 9).

`resign_gate` is pure: events in, the primary model's holdout verdict and the descriptive measures out (round
1's logistic on the round 2 features, the improved fallback). `run_resign_gate` reads the store, records the
verdict in the next `draftsim/gates` version and writes the results JSON.
"""

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Final

import pandas as pd
from sqlalchemy import Connection

from research.draftsim.value.load import load_inputs
from research.draftsim.value.onfield import onfield_values
from research.draftsim.value.resign import apy_mae, fit_apy, fit_fallback, fit_model, fit_trees, judge_gate
from research.draftsim.value.resign_events import labeled_events
from research.draftsim.value.results import latest_record, publish_record

TRAIN_ENDS: Final = range(2013, 2022)
HOLDOUT_ENDS: Final = range(2022, 2026)
# The store as a 2027 pack reads it: contracts signed through 2026 label the 2025 expiries.
GATE_DRAFT_YEAR: Final = 2027
PRIMARY: Final = "trees"
FITTED_ON: Final = "lane 320 re-sign gate round 2, preregistration 2026-12-09"


def _rates_by(frame: pd.DataFrame, column: str) -> dict[str, dict[str, float]]:
    return {
        str(key): {"events": len(group), "resigned": float(group["resigned"].mean())}
        for key, group in frame.groupby(column)
    }


def resign_gate(events: pd.DataFrame) -> dict[str, Any]:
    train = events[events["season"].isin(TRAIN_ENDS)]
    holdout = events[events["season"].isin(HOLDOUT_ENDS)]
    trees = fit_trees(train)
    gate = judge_gate(trees.predict(holdout), train, holdout)
    logistic = fit_model(train)
    fallback = fit_fallback(train)
    apy = fit_apy(train)
    return {
        "passed": gate.passed,
        "primary": PRIMARY,
        "gate": asdict(gate),
        "logistic": asdict(judge_gate(logistic.predict(holdout), train, holdout)),
        "fallback_on_holdout": asdict(judge_gate(fallback.predict(holdout), train, holdout)),
        "apy": {"n_train": apy.n, "holdout_mae_share": apy_mae(apy, holdout),
                "holdout_n": int(((holdout["resigned"] == 1) & holdout["next_apy_share"].notna()).sum())},
        "model": trees.payload(),
        "logistic_model": logistic.payload(),
        "fallback": fallback.payload(),
        "events_by_end": _rates_by(events, "season"),
        "holdout_by_position": _rates_by(holdout, "position"),
        "holdout_by_starter": _rates_by(holdout, "starter"),
    }  # fmt: skip


def run_resign_gate(conn: Connection, now: datetime, results_path: Path | None = None) -> dict[str, Any]:
    record = latest_record(conn)
    if record is None:
        raise ValueError("no gates record (draftsim/gates) is published; run `--task gates` first.")
    inputs = load_inputs(conn, GATE_DRAFT_YEAR, now)
    events = labeled_events(
        inputs.contracts, onfield_values(inputs.seasons), inputs.caps_known, [*TRAIN_ENDS, *HOLDOUT_ENDS]
    )
    summary = resign_gate(events)
    updated = record.with_resign(passed=bool(summary["passed"]))
    summary["gates_version"] = publish_record(conn, updated, now, FITTED_ON)
    summary["record"] = updated.payload()
    if results_path is not None:
        results_path.write_text(json.dumps(summary, indent=2, sort_keys=True, default=float) + "\n")
    return summary
