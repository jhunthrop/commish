"""`python -m research.draftsim --task <name>`: the mock draft's data passes (Lane 311).

    uv run python -m research.draftsim --task all [--draft-year 2027]

Tasks, in the order `all` runs them: `games` (the season before the draft's games and scores, first so the
order never reads stale standings, Lane 322), `contracts`, `draft-outcomes`, `combine`, `trades` (nflverse),
`cap` (the league cap per season), `rookie-scale` (every draft from 2011, the current scale's first),
`ownership` (the coming draft and the two after it), `order` (the coming draft's order from the standings,
written nowhere: phase 3's pack reads it), `prospects` (College Football Data's picks and pre-draft ranks,
every draft from 2005), `boards` (the coming class on each board in use: PFF, ESPN and PFN, Lane 317;
`research.draftsim.boards`). Each task runs in its own transaction and logs one line; `all` stops at the first
that fails.

`pack` (Lane 312, not part of `all`) builds the draft's pack from the store, the gates record and the order
above, validates it and writes it to R2 (CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID) or, with `--out DIR`,
to a local directory laid out as the bucket, and to `model_artifacts`. `--as-of` (pack only) builds as of an
earlier instant, for a past draft. A class with no prospect board fails the pack.

RESEARCH_DATABASE_URL names the database (dev is `localhost:5432/commish`; never production from a laptop).
CFBD_API_KEY is read only by `prospects`. Exit status 1 when a task failed, 2 for an unknown task.
"""

import argparse
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

import httpx
from sqlalchemy import Engine

from research.cli import log_line
from research.db.engine import make_engine
from research.db.url import database_url_from_env
from research.draftsim.boards import board_sources
from research.draftsim.cap_league import derive_league_cap
from research.draftsim.cfbd import CfbdClient, cfbd_api_key
from research.draftsim.draft_order import draft_order
from research.draftsim.pick_ownership import compute_ownership
from research.draftsim.prospects import ingest_board, ingest_cfbd_prospects, settle_positions
from research.draftsim.rookie_scale import fit_rookie_scale
from research.draftsim.value.run import run_pack
from research.errors import ConfigurationError, ResearchError
from research.nightly.r2 import run_store
from research.pipeline.http import Fetcher, LiveFetcher
from research.pipeline.nflverse.client import NflverseClient
from research.pipeline.nflverse.combine import ingest_combine
from research.pipeline.nflverse.config import ByteCaps
from research.pipeline.nflverse.contracts import ingest_contracts
from research.pipeline.nflverse.draft_outcomes import ingest_draft_outcomes
from research.pipeline.nflverse.games import ingest_games
from research.pipeline.nflverse.trades import ingest_trades

TASKS: Final = (
    "games",
    "contracts",
    "draft-outcomes",
    "combine",
    "trades",
    "cap",
    "rookie-scale",
    "ownership",
    "order",
    "prospects",
    "boards",
)
ALL: Final = "all"
PACK: Final = "pack"
ROOKIE_SCALE_FIRST_DRAFT: Final = 2011
CFBD_FIRST_DRAFT: Final = 2005
OWNED_DRAFTS: Final = 3
# The draft is in late April; from May on, the coming draft is next year's.
_NEXT_DRAFT_MONTH: Final = 5


def coming_draft_year(now: datetime) -> int:
    return now.year if now.month < _NEXT_DRAFT_MONTH else now.year + 1


@dataclass(frozen=True)
class TaskContext:
    engine: Engine
    fetcher: Fetcher
    now: datetime
    draft_year: int
    out: str | None = None

    @property
    def nflverse(self) -> NflverseClient:
        return NflverseClient(self.fetcher, max_bytes=ByteCaps.CONTRACTS)


def _games(ctx: TaskContext) -> str:
    with ctx.engine.begin() as conn:
        return ingest_games(conn, NflverseClient(ctx.fetcher), [ctx.draft_year - 1], ctx.now).line()


def _contracts(ctx: TaskContext) -> str:
    with ctx.engine.begin() as conn:
        batch = ingest_contracts(conn, ctx.nflverse, ctx.now)
    return (
        f"{len(batch.contracts)} contracts, {len(batch.years)} cap lines, "
        f"{batch.missing_player_id} with no gsis id, {batch.skipped_lines} lines skipped"
    )


def _draft_outcomes(ctx: TaskContext) -> str:
    with ctx.engine.begin() as conn:
        return f"{ingest_draft_outcomes(conn, ctx.nflverse, ctx.now)} picks"


def _combine(ctx: TaskContext) -> str:
    with ctx.engine.begin() as conn:
        return f"{ingest_combine(conn, ctx.nflverse, ctx.now)} combine rows"


def _trades(ctx: TaskContext) -> str:
    with ctx.engine.begin() as conn:
        batch = ingest_trades(conn, ctx.nflverse, ctx.now)
    latest = max((str(row["trade_date"]) for row in batch.rows), default="none")
    return f"{len(batch.rows)} trade assets, {batch.repeated} repeated, {batch.unreadable} unreadable, latest {latest}"


def _cap(ctx: TaskContext) -> str:
    with ctx.engine.begin() as conn:
        caps = derive_league_cap(conn)
    recent = ", ".join(f"{season} {cap:,.0f}" for season, cap in list(caps.items())[-4:])
    return f"{len(caps)} seasons, {recent}"


def _rookie_scale(ctx: TaskContext) -> str:
    with ctx.engine.begin() as conn:
        drafts = [fit_rookie_scale(conn, year) for year in range(ROOKIE_SCALE_FIRST_DRAFT, ctx.draft_year)]
    fitted = sum(1 for slots in drafts for slot in slots if slot.fitted)
    return f"{sum(len(slots) for slots in drafts)} slots over {len(drafts)} drafts, {fitted} fitted"


def _ownership(ctx: TaskContext) -> str:
    parts = []
    with ctx.engine.begin() as conn:
        for year in range(ctx.draft_year, ctx.draft_year + OWNED_DRAFTS):
            result = compute_ownership(conn, year, ctx.now)
            traded = sum(1 for pick in result.picks if pick.owner_team != pick.original_team)
            parts.append(f"{year} {len(result.picks)} picks ({traded} traded, {result.unresolved} unresolved)")
    return "; ".join(parts)


def _order(ctx: TaskContext) -> str:
    with ctx.engine.connect() as conn:
        order = draft_order(conn, ctx.draft_year, ctx.now)
    first = " ".join(pick.original_team for pick in order.picks if pick.round == 1)
    return f"{ctx.draft_year} {len(order.picks)} picks, final={order.final}, round one {first}"


def _prospects(ctx: TaskContext) -> str:
    client = CfbdClient(ctx.fetcher, cfbd_api_key())
    prospects = ranks = skipped = 0
    for year in range(CFBD_FIRST_DRAFT, ctx.draft_year + 1):
        with ctx.engine.begin() as conn:
            result = ingest_cfbd_prospects(conn, client, year, ctx.now)
        prospects, ranks, skipped = prospects + result.prospects, ranks + result.ranks, skipped + result.skipped
    return f"{prospects} prospects, {ranks} pre-draft ranks, {skipped} picks without a college id"


def _boards(ctx: TaskContext) -> str:
    parts = []
    labels: dict[str, dict[str, str]] = {}
    for source in board_sources(ctx.fetcher, ctx.draft_year):
        with ctx.engine.begin() as conn:
            result = ingest_board(conn, source, ctx.draft_year, ctx.now)
        parts.append(f"{source.name} {result.written} ranks, {result.unmatched} new prospects")
        for prospect_id, spelling in result.labels.items():
            labels.setdefault(prospect_id, {})[source.name] = spelling
    with ctx.engine.begin() as conn:
        moved = settle_positions(conn, labels)
    return "; ".join(parts) + f"; {moved} positions settled anew over the boards"


def _pack(ctx: TaskContext) -> str:
    with httpx.Client() as http, ctx.engine.begin() as conn:
        store = run_store(ctx.out, http)
        return run_pack(conn, store, ctx.draft_year, ctx.now, draft_order).line()


RUNNERS: Final[dict[str, Callable[[TaskContext], str]]] = {
    "games": _games,
    "contracts": _contracts,
    "draft-outcomes": _draft_outcomes,
    "combine": _combine,
    "trades": _trades,
    "cap": _cap,
    "rookie-scale": _rookie_scale,
    "ownership": _ownership,
    "order": _order,
    "prospects": _prospects,
    "boards": _boards,
    PACK: _pack,
}


def run_tasks(names: Sequence[str], run: Callable[[str], str], log: Callable[[str], None]) -> int:
    """Runs each task in order, one log line each; the exit status, 1 at the first failure."""
    for name in names:
        try:
            log(f"draftsim: {name}: {run(name)}")
        except ResearchError as error:
            log(f"draftsim: {name}: FAILED, {error}")
            return 1
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="research.draftsim", description="The mock draft's data passes.")
    parser.add_argument("--task", required=True, choices=(*TASKS, ALL, PACK))
    parser.add_argument("--draft-year", type=int, default=None, help="the coming draft (default: from today)")
    parser.add_argument("--out", default=None, help="pack only: a local directory in place of the bucket")
    parser.add_argument("--as-of", type=datetime.fromisoformat, default=None, help="pack only: build as of")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.task != PACK and (args.out is not None or args.as_of is not None):
        raise ConfigurationError("--out and --as-of belong to --task pack only.")
    now = args.as_of.astimezone(UTC) if args.as_of is not None else datetime.now(UTC)
    engine = make_engine(database_url_from_env())
    fetcher = LiveFetcher()
    try:
        ctx = TaskContext(engine, fetcher, now, args.draft_year or coming_draft_year(now), args.out)
        names = TASKS if args.task == ALL else (args.task,)
        return run_tasks(names, lambda name: RUNNERS[name](ctx), log_line)
    finally:
        fetcher.close()
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
