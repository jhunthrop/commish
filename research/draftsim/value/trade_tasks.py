"""The trade valuation's research tasks (Lanes 332 and 333), run through `python -m research.draftsim.value`:

- `position-premium [--results PATH]`: Lane 332's `p[pos]` fit on the 2016 to 2025 veteran trades, publishing nothing.
- `upgrade-gates [--results PATH]`: gates 1 and 2 of the upgrade rule under the published trade terms.
- `qb-prices --qb-premium P [--results PATH]`: Lane 333's seller grid and gates 1 and 2 with `p[QB] = P` (the engine's
  founder's-prices fit), publishing nothing.
- `trade-terms --premium-results PATH --free-agency-share S [--qb-fit PATH] [--seller-fit PATH] [--seller-floor F]`:
  publishes the next `draftsim/trade-terms` version from the fits' recorded outputs, the seller rule with amendment
  A3's going-rate floor.
"""

import argparse
import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from sqlalchemy import Engine

from research.draftsim.value.premium import run_premium
from research.draftsim.value.seller_fit import run_qb_prices
from research.draftsim.value.trade_terms import TradeTermsError, latest_terms, publish_terms, terms_from_fits
from research.draftsim.value.upgrade_gate import run_upgrade_gates

UPGRADE_TASK: Final = "upgrade-gates"
PREMIUM_TASK: Final = "position-premium"
QB_PRICES_TASK: Final = "qb-prices"
TERMS_TASK: Final = "trade-terms"
TRADE_TASKS: Final = (UPGRADE_TASK, PREMIUM_TASK, QB_PRICES_TASK, TERMS_TASK)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--qb-premium", type=float, help="qb-prices: p[QB] from the engine's fit")
    parser.add_argument("--premium-results", type=Path, help="trade-terms: Lane 332's position-premium results")
    parser.add_argument("--free-agency-share", type=float, help="trade-terms: Lane 331's share")
    parser.add_argument("--qb-fit", type=Path, help="trade-terms: the engine fit's output (p_qb)")
    parser.add_argument("--seller-fit", type=Path, help="trade-terms: the qb-prices run's results")
    parser.add_argument("--seller-floor", type=float, default=0.0, help="trade-terms: the going-rate floor (A3)")


def _read_json(path: Path | None) -> dict[str, Any] | None:
    return json.loads(path.read_text()) if path is not None else None


def _gates_line(summary: dict[str, Any]) -> str:
    one, two = summary["gate1"], summary["gate2"]["rule"]
    return (
        f"terms {summary['terms']['position_premium']} seller {summary['terms']['seller_rule']}; gate 1 real "
        f"{one['rule']['real_rate']:.3f} (current {one['current']['real_rate']:.3f}), lopsided "
        f"{one['rule']['lopsided_rate']:.3f}, {'PASS' if one['passed'] else 'FAIL'}; gate 2 receivers "
        f"{two['receiver_accepts']}, senders {two['sender_accepts']} of {two['priced']}, "
        f"{'PASS' if two['passed'] else 'FAIL'}"
    )


def _premium(conn: Any, args: argparse.Namespace) -> str:
    summary = run_premium(conn, datetime.now(UTC), args.results)
    table = {pos: (row["n"], row["p"]) for pos, row in summary["table"].items()}
    return f"position premium (n, p): {table}"


def _upgrade(conn: Any, args: argparse.Namespace) -> str:
    terms = latest_terms(conn)
    if terms is None:
        raise TradeTermsError("no trade terms (draftsim/trade-terms) are published.")
    return "upgrade gates: " + _gates_line(run_upgrade_gates(conn, datetime.now(UTC), args.results, terms))


def _qb_prices(conn: Any, args: argparse.Namespace) -> str:
    if args.qb_premium is None:
        raise TradeTermsError("qb-prices needs --qb-premium (the engine's founder's-prices fit).")
    summary = run_qb_prices(conn, datetime.now(UTC), args.results, args.qb_premium)
    return f"qb prices: seller {summary['seller']['chosen']}; " + _gates_line(summary)


def _terms(conn: Any, args: argparse.Namespace) -> str:
    premium = _read_json(args.premium_results)
    if premium is None or args.free_agency_share is None:
        raise TradeTermsError("trade-terms needs --premium-results and --free-agency-share.")
    terms = terms_from_fits(premium.get("premium", premium), args.free_agency_share, _read_json(args.qb_fit),
                            _read_json(args.seller_fit), args.seller_floor)  # fmt: skip
    now = datetime.now(UTC)
    version = publish_terms(conn, terms, now, f"trade terms {now:%Y-%m-%d}: {sorted(terms.provenance.values())}")
    return f"trade terms v{version}: {terms.payload()}"


_RUNS: Final[dict[str, Callable[[Any, argparse.Namespace], str]]] = {
    UPGRADE_TASK: _upgrade, PREMIUM_TASK: _premium, QB_PRICES_TASK: _qb_prices, TERMS_TASK: _terms,
}  # fmt: skip


def run_trade_task(engine: Engine, args: argparse.Namespace) -> int:
    try:
        with engine.begin() as conn:
            line = _RUNS[args.task](conn, args)
    finally:
        engine.dispose()
    sys.stdout.write(line + chr(10))
    return 0
