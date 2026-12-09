"""THE RE-SIGN GATE, RUN ONCE (Lane 318, re-sign preregistration sections 4 to 7 and 9).

`resign_gate` is pure: events in, the holdout verdict and its measures out. `run_resign_gate` reads the store,
records the verdict in the next `draftsim/gates` version and writes the results JSON.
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
from research.draftsim.value.resign import apy_mae, fit_apy, fit_fallback, fit_model, judge_gate
from research.draftsim.value.resign_events import labeled_events
from research.draftsim.value.results import latest_record, publish_record

TRAIN_ENDS: Final = range(2013, 2022)
HOLDOUT_ENDS: Final = range(2022, 2026)
# The store as a 2027 pack reads it: contracts signed through 2026 label the 2025 expiries.
GATE_DRAFT_YEAR: Final = 2027


def resign_gate(events: pd.DataFrame) -> dict[str, Any]:
    train = events[events["season"].isin(TRAIN_ENDS)]
    holdout = events[events["season"].isin(HOLDOUT_ENDS)]
    model = fit_model(train)
    gate = judge_gate(model.predict(holdout), train, holdout)
    fallback = judge_gate(fit_fallback(train).predict(holdout), train, holdout)
    apy = fit_apy(train)
    by_season = {
        str(season): {"events": len(group), "resigned": float(group["resigned"].mean())}
        for season, group in events.groupby("season")
    }
    return {
        "passed": gate.passed,
        "gate": asdict(gate),
        "fallback_on_holdout": asdict(fallback),
        "apy": {"n_train": apy.n, "holdout_mae_share": apy_mae(apy, holdout),
                "holdout_n": int(((holdout["resigned"] == 1) & holdout["next_apy_share"].notna()).sum())},
        "model": model.payload(),
        "events_by_end": by_season,
        "holdout_by_position": {
            str(pos): {"events": len(group), "resigned": float(group["resigned"].mean())}
            for pos, group in holdout.groupby("position")
        },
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
    summary["gates_version"] = publish_record(conn, updated, now, "lane 318 re-sign gate, preregistration 2026-12-09")
    summary["record"] = updated.payload()
    if results_path is not None:
        results_path.write_text(json.dumps(summary, indent=2, sort_keys=True, default=float) + "\n")
    return summary
