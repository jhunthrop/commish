"""`python -m research.draftsim.value --task season-inputs --last 2026 [--first 2013]`: the value inputs' ingest;
`--task gates [--results PATH]`: every preregistered gate, recorded as the `draftsim/gates` artifact;
`--task gates-round3 [--results PATH]`: round 3's trade gate (current picks valued by each team's pick
rule), run once; a pass records
the next `draftsim/gates` version; `--task resign-gate-round3 [--results PATH]`: Lane 321's re-sign gate (round 3,
which supersedes rounds 1 and 2), run once, its verdict recorded in the next `draftsim/gates` version;
`--task resign-gate-round4 [--results PATH]`: Lane 326's confirmatory gate on the expiries after the 2026 season
with a known outcome, run once on or after 2027-03-25, recorded either way; `--task resign-round4-describe
[--results PATH]`: round 4's descriptive run on 2022 to 2025 and the named cases, recording nothing;
`--task resign-adopt-round4-interim [--results PATH]`: the fourth look's checks (amendment A2.1), round 4
recorded as an interim when they pass; `--task qb-premium [--results PATH]`: Lane 328's veteran quarterback premium,
measured on the store's trades and gated against round 3's trade gate, publishing nothing;
`--task qb-premium-publish --results PATH`: the next `draftsim/gates` record with that run's `q`, once gate 1
passed in it and gates 2 and 3 passed on the engine; `--task qb-premium-gate1 --premium Q
[--results PATH]`: amendment A1's gate 1 at the anchored q, publishing nothing.

Writes RESEARCH_DATABASE_URL. The pack runs through `python -m research.draftsim --task pack`.
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from sqlalchemy import Engine

from research.db.engine import make_engine
from research.db.url import database_url_from_env
from research.draftsim.value.qb_premium import publish_premium, run_anchored_gate, run_qb_premium
from research.draftsim.value.resign_gate import run_resign_gate
from research.draftsim.value.resign_round4 import run_adopt_interim, run_describe, run_resign_gate_round4
from research.draftsim.value.round3 import run_round3
from research.draftsim.value.run import run_gates
from research.draftsim.value.season_inputs import FIRST_SNAP_SEASON, ingest_player_seasons
from research.pipeline.http import LiveFetcher
from research.pipeline.nflverse.client import NflverseClient

GATE_TASK: Final = "resign-gate-round4"
DESCRIBE_TASK: Final = "resign-round4-describe"
ADOPT_TASK: Final = "resign-adopt-round4-interim"
ROUND4_TASKS: Final = (GATE_TASK, DESCRIBE_TASK, ADOPT_TASK)
QB_TASK: Final = "qb-premium"
QB_PUBLISH_TASK: Final = "qb-premium-publish"
QB_GATE_TASK: Final = "qb-premium-gate1"


def _qb_premium(engine: Engine, task: str, results: Path | None, premium: float | None) -> int:
    try:
        with engine.begin() as conn:
            if task == QB_GATE_TASK:
                if premium is None:
                    raise SystemExit("--task qb-premium-gate1 needs --premium")
                gate = run_anchored_gate(conn, datetime.now(UTC), premium, results)["gate1"]
                after = gate["with_premium"]
                sys.stdout.write(
                    f"qb premium gate 1 at q {premium}: real {after['real_rate']:.3f}, lopsided "
                    f"{after['lopsided_rate']:.3f}, {'PASS' if gate['passed'] else 'FAIL'}" + chr(10)
                )
                return 0
            if task == QB_PUBLISH_TASK:
                if results is None:
                    raise SystemExit("--task qb-premium-publish needs --results")
                version = publish_premium(conn, datetime.now(UTC), results)
                sys.stdout.write(f"qb premium published: gates v{version}" + chr(10))
                return 0
            summary = run_qb_premium(conn, datetime.now(UTC), results)
    finally:
        engine.dispose()
    measured = summary.get("measurement", {})
    gate = summary.get("gate1", {})
    sys.stdout.write(
        f"qb premium: {len(summary['trades'])} trades priced, q* {measured.get('q_star')}, interval "
        f"{measured.get('interval_80')}, q {measured.get('shipped_q')}, gate 1 "
        f"{'PASS' if gate.get('passed') else 'FAIL'}, status {summary.get('status', 'measured')}" + chr(10)
    )
    return 0


def _round4(engine: Engine, task: str, results: Path | None) -> int:
    run = {GATE_TASK: run_resign_gate_round4, DESCRIBE_TASK: run_describe, ADOPT_TASK: run_adopt_interim}[task]
    try:
        with engine.begin() as conn:
            summary = run(conn, datetime.now(UTC), results)
    finally:
        engine.dispose()
    judged = summary.get("round4_all_events", summary)
    verdict = {
        GATE_TASK: "PASS" if judged["passed"] else "FAIL",
        DESCRIBE_TASK: "descriptive, not a gate",
        ADOPT_TASK: f"interim {'ADOPTED' if summary.get('interim', {}).get('passed') else 'NOT ADOPTED'}",
    }[task]
    gate, subgroup = judged["gate"], judged["subgroup"]
    sys.stdout.write(
        f"{task}: skill {gate['skill']:.3f}, slope {gate['slope']:.3f}, rookie-deal spearman "
        f"{subgroup['spearman']}, quartile gap {subgroup['quartile_gap']} on {gate['n_holdout']} events, "
        f"{verdict}, gates v{summary.get('gates_version')}" + chr(10)
    )
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m research.draftsim.value")
    parser.add_argument(
        "--task",
        choices=(
            "season-inputs", "gates", "gates-round3", "resign-gate-round3", *ROUND4_TASKS, QB_TASK, QB_PUBLISH_TASK,
            QB_GATE_TASK,
        ),
        required=True,
    )  # fmt: skip
    parser.add_argument("--first", type=int, default=FIRST_SNAP_SEASON)
    parser.add_argument("--last", type=int)
    parser.add_argument("--results", type=Path)
    parser.add_argument("--premium", type=float, help="qb-premium-gate1 only: the anchored q (amendment A1)")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    engine = make_engine(database_url_from_env())
    if args.task in (QB_TASK, QB_PUBLISH_TASK, QB_GATE_TASK):
        return _qb_premium(engine, args.task, args.results, args.premium)
    if args.task in ROUND4_TASKS:
        return _round4(engine, args.task, args.results)
    if args.task == "resign-gate-round3":
        try:
            with engine.begin() as conn:
                summary = run_resign_gate(conn, datetime.now(UTC), args.results)
        finally:
            engine.dispose()
        gate = summary["gate"]
        verdict = "PASS" if summary["passed"] else "FAIL"
        sys.stdout.write(
            f"re-sign gate round 3 ({summary['primary']}): skill {gate['skill']:.3f}, slope {gate['slope']:.3f} on {gate['n_holdout']} holdout "
            f"events, {verdict}, gates v{summary['gates_version']}" + chr(10)
        )
        return 0
    if args.task == "gates-round3":
        try:
            with engine.begin() as conn:
                summary = run_round3(conn, datetime.now(UTC), args.results)
        finally:
            engine.dispose()
        trade = summary["trade"]
        verdict = "PASS" if summary["passed"] else "FAIL"
        sys.stdout.write(
            f"round 3 on fit {summary['fit_drafts']}: m0 {trade['m0']} (found {trade['m0_found']}), test real "
            f"{trade['real_rate']:.3f}, lopsided {trade['lopsided_rate']:.3f}, {verdict}" + chr(10)
        )
        return 0
    if args.task == "gates":
        try:
            with engine.begin() as conn:
                summary = run_gates(conn, datetime.now(UTC), args.results)
        finally:
            engine.dispose()
        trade = summary["trade"]
        sys.stdout.write(
            f"gates v{summary['gates_version']}: failed positions {summary['record']['failed_positions'] or 'none'}, "
            f"m0 {trade['m0']}, real {trade['real_rate']:.3f}, lopsided {trade['lopsided_rate']:.3f}\n"
        )
        return 0
    if args.last is None:
        parser.error("--task season-inputs needs --last")
    fetcher = LiveFetcher()
    try:
        with engine.begin() as conn:
            reports = ingest_player_seasons(
                conn, NflverseClient(fetcher), range(args.first, args.last + 1), datetime.now(UTC)
            )
    finally:
        fetcher.close()
        engine.dispose()
    for report in reports:
        sys.stdout.write(f"season-inputs {report.season}: {report.rows} rows, {report.unmapped_pfr_ids} unmapped\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
