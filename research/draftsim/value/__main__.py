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
recorded as an interim when they pass; `--task wins-gates [--results PATH]`: Lane 331's wins fit and gates 1 and
2 of worth in wins under the upgrade rule, publishing nothing;
`--task free-agency-share --cache DIR [--results PATH]`: Lane 331's `φ` from ESPN's transactions feed (cached in
`DIR`) and the store's contracts, reading only.

Writes RESEARCH_DATABASE_URL. The pack runs through `python -m research.draftsim --task pack`.
"""

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from sqlalchemy import Engine

from research.db.engine import make_engine
from research.db.url import database_url_from_env
from research.draftsim.value.build import first_seasons, is_veteran
from research.draftsim.value.free_agency import fit_share
from research.draftsim.value.load import load_inputs
from research.draftsim.value.onfield import onfield_values
from research.draftsim.value.resign_gate import run_resign_gate
from research.draftsim.value.resign_round4 import run_adopt_interim, run_describe, run_resign_gate_round4
from research.draftsim.value.round3 import run_round3
from research.draftsim.value.run import run_gates
from research.draftsim.value.season_inputs import FIRST_SNAP_SEASON, ingest_player_seasons
from research.draftsim.value.upgrade_gate import run_wins_gates
from research.pipeline.http import LiveFetcher
from research.pipeline.nflverse.client import NflverseClient

GATE_TASK: Final = "resign-gate-round4"
DESCRIBE_TASK: Final = "resign-round4-describe"
ADOPT_TASK: Final = "resign-adopt-round4-interim"
ROUND4_TASKS: Final = (GATE_TASK, DESCRIBE_TASK, ADOPT_TASK)
UPGRADE_TASK: Final = "wins-gates"
FREE_AGENCY_TASK: Final = "free-agency-share"
# The pack whose contracts and seasons the free-agency share reads (every season it covers is before it).
FREE_AGENCY_PACK: Final = 2027


def _free_agency(engine: Engine, cache: Path | None, results: Path | None) -> int:
    if cache is None:
        raise SystemExit("--task free-agency-share needs --cache")
    fetcher = LiveFetcher()
    try:
        with engine.begin() as conn:
            inputs = load_inputs(conn, FREE_AGENCY_PACK, datetime.now(UTC))
        first = first_seasons(onfield_values(inputs.seasons))
        summary = fit_share(
            fetcher, cache, inputs.contracts, inputs.caps_known, first_season=first, is_veteran=is_veteran
        )
    finally:
        fetcher.close()
        engine.dispose()
    if results is not None:
        results.write_text(json.dumps(summary, indent=2) + chr(10))
    sys.stdout.write(f"free-agency share {summary['free_agency_share']}" + chr(10))
    return 0


def _wins_gates(engine: Engine, results: Path | None) -> int:
    try:
        with engine.begin() as conn:
            summary = run_wins_gates(conn, datetime.now(UTC), results)
    finally:
        engine.dispose()
    one, two = summary["gate1"], summary["gate2"]["rule"]
    sys.stdout.write(
        f"wins gates: model {summary['wins']['model']}; gate 1 real {one['rule']['real_rate']:.3f} (current "
        f"{one['current']['real_rate']:.3f}), lopsided {one['rule']['lopsided_rate']:.3f}, "
        f"{'PASS' if one['passed'] else 'FAIL'}; gate 2 receivers {two['receiver_accepts']}, senders "
        f"{two['sender_accepts']} of {two['priced']}, {'PASS' if two['passed'] else 'FAIL'}" + chr(10)
    )
    return 0


def _value_round(engine: Engine, args: argparse.Namespace) -> int:
    """Lane 331's two read-only tasks: the free-agency share and the wins gates."""
    if args.task == FREE_AGENCY_TASK:
        return _free_agency(engine, args.cache, args.results)
    return _wins_gates(engine, args.results)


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
            "season-inputs", "gates", "gates-round3", "resign-gate-round3", *ROUND4_TASKS, UPGRADE_TASK,
            FREE_AGENCY_TASK,
        ),
        required=True,
    )  # fmt: skip
    parser.add_argument("--first", type=int, default=FIRST_SNAP_SEASON)
    parser.add_argument("--last", type=int)
    parser.add_argument("--results", type=Path)
    parser.add_argument("--cache", type=Path, help="free-agency-share only: the feed's cache folder")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    engine = make_engine(database_url_from_env())
    if args.task in (FREE_AGENCY_TASK, UPGRADE_TASK):
        return _value_round(engine, args)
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
