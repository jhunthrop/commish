"""QB WORTH ROUND 2, run once (docs/research/2026-12-10-nfl-draft-qb-worth-round2-preregistration.md).

Part A (who owns a sack) first, then round 1's leave-one-season-out gate for QB on three models: the
current one, Candidate 1 and Candidate 2. A passing candidate (the lower pooled RMSE of those that pass)
is recorded in the next `draftsim/gates` version as `qb_worth`; none passing records nothing. The summary
carries the named QBs' 2027 `V_hat` and worth, before and after.
"""

import json
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from sqlalchemy import Connection

from research.draftsim.value.build import ValueFits, fit_values
from research.draftsim.value.load import load_inputs
from research.draftsim.value.money import POINT
from research.draftsim.value.onfield import load_player_seasons, onfield_values
from research.draftsim.value.projection import GATE_MIN_FOLDS_WON, TRAIN_TARGETS, FoldErrors, fold_errors, pairs
from research.draftsim.value.qb_worth import QB, QB_SACK_SHARE, QbWorth, availability_for, rates_for, require_sack_yards
from research.draftsim.value.results import latest_record, publish_record
from research.draftsim.value.sack_ownership import sack_ownership

LOG: Final = logging.getLogger(__name__)
LAST_COMPLETE_SEASON: Final = 2025
PART_A_SEASONS: Final = tuple(range(2013, LAST_COMPLETE_SEASON + 1))
CASE_DRAFT: Final = 2027
MOVERS: Final = 5
CASES: Final = (
    "Justin Herbert", "Lamar Jackson", "Jalen Hurts", "Josh Allen", "Joe Burrow", "Patrick Mahomes",
    "Dak Prescott", "Jordan Love", "Trevor Lawrence", "C.J. Stroud", "Malik Willis",
)  # fmt: skip
CANDIDATES: Final = (QbWorth.FULL, QbWorth.AVAILABILITY)


def _rmse(errors: np.ndarray) -> float:
    return float(np.sqrt(np.mean(errors**2)))


@dataclass(frozen=True)
class Column:
    """One model's gate column for QB."""

    model: QbWorth
    folds: tuple[FoldErrors, ...]

    @property
    def pooled(self) -> float:
        return _rmse(np.concatenate([f.model for f in self.folds]))

    @property
    def baseline(self) -> float:
        return _rmse(np.concatenate([f.base for f in self.folds]))

    @property
    def ratio(self) -> float:
        return self.pooled / self.baseline

    def by_fold(self) -> dict[int, float]:
        return {f.target: _rmse(f.model) for f in self.folds}


def gate_column(seasons: pd.DataFrame, model: QbWorth) -> Column:
    values = onfield_values(seasons, rates_for(model))
    errors = fold_errors(pairs(values, TRAIN_TARGETS), availability=availability_for(model))
    return Column(model, tuple(errors[QB]))


def judge(current: Column, candidate: Column) -> dict[str, Any]:
    """The preregistered pass: a lower pooled RMSE and 6 of 11 folds won; Candidate 1 also a lower ratio to its
    own `V[T-1]` baseline than the current model's."""
    mine, theirs = candidate.by_fold(), current.by_fold()
    won = sum(mine[t] < theirs[t] for t in theirs)
    beats = candidate.pooled < current.pooled
    skill = candidate.ratio < current.ratio if candidate.model is QbWorth.FULL else None
    passed = beats and won >= GATE_MIN_FOLDS_WON and skill is not False
    return {"lower_pooled_rmse": beats, "folds_won": won, "folds": len(theirs),
            "lower_ratio_to_own_baseline": skill, "passed": passed}  # fmt: skip


def column_payload(column: Column) -> dict[str, Any]:
    return {"model": column.model.name, "n": sum(len(f.model) for f in column.folds), "pooled_rmse": column.pooled,
            "baseline_rmse": column.baseline, "ratio_to_baseline": column.ratio,
            "by_fold": {str(t): r for t, r in column.by_fold().items()},
            "baseline_by_fold": {str(f.target): _rmse(f.base) for f in column.folds}}  # fmt: skip


def chosen(columns: Mapping[QbWorth, Column], verdicts: Mapping[QbWorth, Mapping[str, Any]]) -> QbWorth | None:
    passing = [m for m in CANDIDATES if verdicts[m]["passed"]]
    return min(passing, key=lambda m: columns[m].pooled) if passing else None


def qb_reads(fits: ValueFits) -> dict[str, dict[str, Any]]:
    """Every projected QB's first-season `V_hat` and worth in points, by player id."""
    line, cap = fits.lines[QB], fits.caps[fits.draft_year]
    return {
        key: {"name": p.name, "v_hat": p.v_hat[0], "worth": line.share(p.v_hat[0]) * cap / POINT}
        for key, p in fits.projections.items()
        if p.snap_position == QB
    }


def cases(before: Mapping[str, Mapping[str, Any]], after: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """The named QBs and the five whose worth moves most, before and after."""
    rows = {
        key: {"name": b["name"], "v_hat_before": b["v_hat"], "v_hat_after": after[key]["v_hat"],
              "worth_before": b["worth"], "worth_after": after[key]["worth"],
              "move": after[key]["worth"] - b["worth"]}
        for key, b in before.items() if key in after
    }  # fmt: skip
    named = [r for r in rows.values() if r["name"] in CASES]
    movers = sorted((r for r in rows.values() if r["name"] not in CASES), key=lambda r: -abs(r["move"]))
    return {"named": sorted(named, key=lambda r: CASES.index(r["name"])), "movers": movers[:MOVERS]}


def _case_reads(conn: Connection, now: datetime, models: Sequence[QbWorth]) -> dict[QbWorth, dict[str, Any]]:
    inputs = load_inputs(conn, CASE_DRAFT, now)
    return {m: qb_reads(fit_values(inputs, qb_worth=m)) for m in models}


def run_qb_round2(conn: Connection, now: datetime, results_path: Path | None = None) -> dict[str, Any]:
    seasons = load_player_seasons(conn, LAST_COMPLETE_SEASON)
    require_sack_yards(seasons)
    part_a = sack_ownership(onfield_values(seasons), PART_A_SEASONS)
    if part_a["w_rounded"] != QB_SACK_SHARE:
        raise ValueError(f"Part A reads w = {part_a['w']:.3f}, not the fixed {QB_SACK_SHARE}: the store moved.")
    columns = {m: gate_column(seasons, m) for m in (QbWorth.ROUND1, *CANDIDATES)}
    verdicts = {m: judge(columns[QbWorth.ROUND1], columns[m]) for m in CANDIDATES}
    shipped = chosen(columns, verdicts)
    shown = shipped or min(CANDIDATES, key=lambda m: columns[m].pooled)
    reads = _case_reads(conn, now, (QbWorth.ROUND1, shown))
    summary: dict[str, Any] = {
        "part_a": part_a,
        "gate": {m.name: column_payload(c) for m, c in columns.items()},
        "verdicts": {m.name: v for m, v in verdicts.items()},
        "shipped": shipped.name if shipped else None,
        "cases_model": shown.name,
        "cases": cases(reads[QbWorth.ROUND1], reads[shown]),
        "gates_version": None,
    }
    if shipped is not None:
        summary["gates_version"] = _publish(conn, now, shipped)
    LOG.info("qb worth round 2: shipped %s, gates v%s", summary["shipped"], summary["gates_version"])
    if results_path is not None:
        results_path.write_text(json.dumps(summary, indent=2, sort_keys=True, default=float) + "\n")
    return summary


def _publish(conn: Connection, now: datetime, model: QbWorth) -> int:
    previous = latest_record(conn)
    if previous is None:
        raise ValueError("no gates record (draftsim/gates) to carry forward; run `--task gates` first.")
    record = replace(previous, qb_worth=int(model))
    return publish_record(conn, record, now, "lane 327 qb worth round 2, preregistration 2026-12-10")
