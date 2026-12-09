"""`python -m research.draftsim.value --task season-inputs --last 2026 [--first 2013]`: the value inputs' ingest;
`--task gates [--results PATH]`: every preregistered gate, recorded as the `draftsim/gates` artifact;
`--task gates-round3 [--results PATH]`: round 3's trade gate (current picks valued by each team's pick
rule), run once; a pass records
the next `draftsim/gates` version; `--task resign-gate-round2 [--results PATH]`: Lane 320's re-sign gate (round 2,
which supersedes Lane 318's round 1), run once, its verdict recorded in the next `draftsim/gates` version.

Writes RESEARCH_DATABASE_URL. The pack runs through `python -m research.draftsim --task pack`.
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from research.db.engine import make_engine
from research.db.url import database_url_from_env
from research.draftsim.value.resign_gate import run_resign_gate
from research.draftsim.value.round3 import run_round3
from research.draftsim.value.run import run_gates
from research.draftsim.value.season_inputs import FIRST_SNAP_SEASON, ingest_player_seasons
from research.pipeline.http import LiveFetcher
from research.pipeline.nflverse.client import NflverseClient


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m research.draftsim.value")
    parser.add_argument(
        "--task", choices=("season-inputs", "gates", "gates-round3", "resign-gate-round2"), required=True
    )
    parser.add_argument("--first", type=int, default=FIRST_SNAP_SEASON)
    parser.add_argument("--last", type=int)
    parser.add_argument("--results", type=Path)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    engine = make_engine(database_url_from_env())
    if args.task == "resign-gate-round2":
        try:
            with engine.begin() as conn:
                summary = run_resign_gate(conn, datetime.now(UTC), args.results)
        finally:
            engine.dispose()
        gate = summary["gate"]
        verdict = "PASS" if summary["passed"] else "FAIL"
        sys.stdout.write(
            f"re-sign gate round 2 ({summary['primary']}): skill {gate['skill']:.3f}, slope {gate['slope']:.3f} on {gate['n_holdout']} holdout "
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
