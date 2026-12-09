"""`python -m research.draftsim.value --task season-inputs [--first 2013 --last 2026]`: the value inputs' ingest.

Writes RESEARCH_DATABASE_URL. The gates and the pack run through `python -m research.draftsim`.
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from datetime import UTC, datetime

from research.db.engine import make_engine
from research.db.url import database_url_from_env
from research.draftsim.value.season_inputs import FIRST_SNAP_SEASON, ingest_player_seasons
from research.pipeline.http import LiveFetcher
from research.pipeline.nflverse.client import NflverseClient


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m research.draftsim.value")
    parser.add_argument("--task", choices=("season-inputs",), required=True)
    parser.add_argument("--first", type=int, default=FIRST_SNAP_SEASON)
    parser.add_argument("--last", type=int, required=True)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    engine = make_engine(database_url_from_env())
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
