"""`python -m research.draftsim.value --task season-inputs --last 2026 [--first 2013]`: the value inputs' ingest;
`--task gates [--results PATH]`: every preregistered gate, recorded as the `draftsim/gates` artifact.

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
from research.draftsim.value.run import run_gates
from research.draftsim.value.season_inputs import FIRST_SNAP_SEASON, ingest_player_seasons
from research.pipeline.http import LiveFetcher
from research.pipeline.nflverse.client import NflverseClient


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m research.draftsim.value")
    parser.add_argument("--task", choices=("season-inputs", "gates"), required=True)
    parser.add_argument("--first", type=int, default=FIRST_SNAP_SEASON)
    parser.add_argument("--last", type=int)
    parser.add_argument("--results", type=Path)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    engine = make_engine(database_url_from_env())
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
