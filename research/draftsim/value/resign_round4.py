"""THE RE-SIGN GATE, ROUND 4 (Lane 326, round 4 preregistration): round 3's calibrated trees on the rookie-deal reads.

`judge_round4` is pure: round 4 events in, the primary model's verdict on a holdout (skill, slope and the rookie-deal
subgroup) out. `run_describe` is the descriptive run on 2022 to 2025: round 4 and round 3 side by side and the named
cases as a 2027 pack reads them. It records nothing. Amendment A2: `run_adopt_interim` reruns that run as the
declared fourth look and, when its checks pass, records round 4 as an interim in the next `draftsim/gates` version.
`run_resign_gate_round4` is the confirmatory gate on the expiries after the 2026 season whose outcome is known,
refused before `LABELS_COMPLETE`. A pass records round 4 as confirmed, a failure returns the pack to round 3.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from sqlalchemy import Connection

from research.draftsim.value.build import Core, build_core, fit_values
from research.draftsim.value.expiring import ResignChoice
from research.draftsim.value.load import PackInputs, load_inputs
from research.draftsim.value.onfield import onfield_values
from research.draftsim.value.resign import (
    ROUND3,
    ROUND4,
    SLOPE_BAND,
    FeatureSet,
    fit_calibrated_trees,
    judge_gate,
    reliability,
)
from research.draftsim.value.resign_events import Round4Events, draft_rounds, labeled_events
from research.draftsim.value.results import GateRecord, latest_record, publish_record

# Section 0: the fresh holdout and the training it is judged after; the store read as a 2028 pack reads it.
GATE_TRAIN_ENDS: Final = range(2013, 2026)
GATE_HOLDOUT_ENDS: Final = range(2026, 2027)
GATE_DRAFT_YEAR: Final = 2028
LABELS_COMPLETE: Final = datetime(2027, 3, 25, tzinfo=UTC)  # amendment A2.2
SMALL_HOLDOUT: Final = 300
BOOTSTRAP_RESAMPLES: Final = 1000
BOOTSTRAP_LEVEL: Final = 0.90
# Section 5's rookie-deal subgroup.
MIN_SPEARMAN: Final = 0.3
MIN_QUARTILE_GAP: Final = 0.2
QUARTILES: Final = 4
# Section 6: the descriptive run, on the years every earlier round used.
DESCRIBE_TRAIN_ENDS: Final = range(2013, 2022)
DESCRIBE_ENDS: Final = range(2022, 2026)
DESCRIBE_DRAFT_YEAR: Final = 2027
CASE_LAST_SLOT: Final = 257
CASES: Final = (
    ("LAC", "Ladd McConkey"), ("LAC", "Tre Harris"), ("LAC", "Quentin Johnston"), ("LAC", "KeAndre Lambert-Smith"),
    ("LAC", "Brenen Thompson"), ("CHI", "Caleb Williams"), ("WAS", "Jayden Daniels"), ("NE", "Drake Maye"),
    ("ATL", "Michael Penix Jr."), ("DEN", "Bo Nix"),
)  # fmt: skip
CASE_NEEDS: Final = (("LAC", "WR"), ("NYJ", "QB"))
FITTED_ON: Final = "lane 326 re-sign gate round 4, preregistration 2026-12-10"
# Amendment A2.1: the interim adoption's checks on the fourth look, and the statuses the gates record carries.
INTERIM_MIN_SKILL_GAIN: Final = 0.02
INTERIM_STATUS: Final = "interim, fourth look"
CONFIRMED_STATUS: Final = "confirmed"
FAILED_STATUS: Final = "round 4 failed its confirmatory gate"
INTERIM_FITTED_ON: Final = "lane 326 re-sign round 4 interim adoption, amendment A2.1"


def rookie_subgroup(predicted: np.ndarray, frame: pd.DataFrame) -> dict[str, Any]:
    """On rookie-deal events: Spearman between worth `v` and the chance, and the top quartile's mean chance over the
    bottom's (quartiles by `v`, ties in event order)."""
    rookie = frame["rookie_deal"].to_numpy(float) > 0
    v = frame["v"].to_numpy(float)[rookie]
    p = np.asarray(predicted, dtype=float)[rookie]
    if len(v) < QUARTILES:
        return {"events": len(v), "spearman": None, "quartile_gap": None, "passed": False}
    spearman = float(pd.Series(v).corr(pd.Series(p), method="spearman"))
    quartiles = np.array_split(np.argsort(v, kind="stable"), QUARTILES)
    bottom, top = float(np.mean(p[quartiles[0]])), float(np.mean(p[quartiles[-1]]))
    gap = top - bottom
    return {
        "events": len(v), "spearman": spearman, "bottom_quartile_mean": bottom, "top_quartile_mean": top,
        "quartile_gap": gap, "passed": spearman > MIN_SPEARMAN and gap >= MIN_QUARTILE_GAP,
    }  # fmt: skip


def bootstrap_interval(predicted: np.ndarray, train: pd.DataFrame, holdout: pd.DataFrame) -> dict[str, list[float]]:
    """Section 0's 90% interval on skill and slope over resampled holdout events (seed 0)."""
    rng = np.random.default_rng(0)
    skills, slopes = [], []
    for _ in range(BOOTSTRAP_RESAMPLES):
        index = rng.integers(0, len(holdout), len(holdout))
        gate = judge_gate(predicted[index], train, holdout.iloc[index])
        skills.append(gate.skill)
        slopes.append(gate.slope)
    tails = [(1 - BOOTSTRAP_LEVEL) / 2 * 100, (1 + BOOTSTRAP_LEVEL) / 2 * 100]
    return {"skill": [float(x) for x in np.percentile(skills, tails)],
            "slope": [float(x) for x in np.percentile(slopes, tails)]}  # fmt: skip


def judge_round4(train: pd.DataFrame, holdout: pd.DataFrame, features: FeatureSet = ROUND4) -> dict[str, Any]:
    """The calibrated trees in `features`, fitted on `train`, judged on `holdout` (section 5)."""
    predicted = fit_calibrated_trees(train, features).predict(holdout)
    gate = judge_gate(predicted, train, holdout)
    subgroup = rookie_subgroup(predicted, holdout)
    out: dict[str, Any] = {
        "gate": asdict(gate), "subgroup": subgroup, "passed": gate.passed and bool(subgroup["passed"]),
        "reliability": reliability(predicted, holdout["resigned"].to_numpy(int)),
    }  # fmt: skip
    if len(holdout) < SMALL_HOLDOUT:
        out["bootstrap_90"] = bootstrap_interval(predicted, train, holdout)
    return out


def _events(inputs: PackInputs, ends: Sequence[int]) -> pd.DataFrame:
    return labeled_events(
        inputs.contracts, onfield_values(inputs.seasons), inputs.caps_known, ends,
        round4=Round4Events(draft_rounds(inputs.draft_picks)),
    )  # fmt: skip


def run_resign_gate_round4(conn: Connection, now: datetime, results_path: Path | None = None) -> dict[str, Any]:
    if now < LABELS_COMPLETE:
        raise ValueError(
            f"round 4's holdout (expiries after the 2026 season) is not labeled until {LABELS_COMPLETE.date()}; "
            "the preregistration runs it once, then."
        )
    record = latest_record(conn)
    if record is None:
        raise ValueError("no gates record (draftsim/gates) is published; run `--task gates` first.")
    events = _events(load_inputs(conn, GATE_DRAFT_YEAR, now), [*GATE_TRAIN_ENDS, *GATE_HOLDOUT_ENDS])
    holdout = events[events["season"].isin(GATE_HOLDOUT_ENDS)]
    summary = judge_round4(events[events["season"].isin(GATE_TRAIN_ENDS)], holdout[holdout["outcome_known"]])
    summary["excluded_unknown_outcome"] = int((~holdout["outcome_known"].astype(bool)).sum())
    summary["gates_version"] = publish_record(conn, confirmed_record(record, passed=summary["passed"]), now, FITTED_ON)
    _write(summary, results_path)
    return summary


def confirmed_record(record: GateRecord, *, passed: bool) -> GateRecord:
    """Amendment A2.2: round 4 confirmed, or round 3 back in the pack; either way the interim piece drops."""
    if passed:
        return record.with_resign_round(ROUND4.round, CONFIRMED_STATUS)
    return record.with_resign_round(ROUND3.round, FAILED_STATUS)


def interim_checks(described: Mapping[str, Any]) -> dict[str, Any]:
    """Amendment A2.1 on the descriptive run: round 4 beats round 3 on round 3's events by the skill margin, keeps
    the slope in its band there, and passes the rookie-deal checks on round 3's events and on all of its own."""
    round4, round3 = described["round4_ordinary_events"], described["round3_ordinary_events"]
    gain = float(round4["gate"]["skill"]) - float(round3["gate"]["skill"])
    slope = float(round4["gate"]["slope"])
    checks = {
        "skill_gain": gain, "skill_gain_passed": gain >= INTERIM_MIN_SKILL_GAIN,
        "slope": slope, "slope_passed": SLOPE_BAND[0] <= slope <= SLOPE_BAND[1],
        "subgroup_passed": bool(round4["subgroup"]["passed"])
        and bool(described["round4_all_events"]["subgroup"]["passed"]),
    }  # fmt: skip
    return {**checks, "passed": checks["skill_gain_passed"] and checks["slope_passed"] and checks["subgroup_passed"]}


def run_adopt_interim(conn: Connection, now: datetime, results_path: Path | None = None) -> dict[str, Any]:
    record = latest_record(conn)
    if record is None:
        raise ValueError("no gates record (draftsim/gates) is published; run `--task gates` first.")
    inputs = load_inputs(conn, DESCRIBE_DRAFT_YEAR, now)
    described = describe(_events(inputs, [*DESCRIBE_TRAIN_ENDS, *DESCRIBE_ENDS]))
    summary = {**described, "interim": interim_checks(described)}
    adopted = record.with_resign_round(ROUND4.round, INTERIM_STATUS, interim=True)
    summary["gates_version"] = (
        publish_record(conn, adopted, now, INTERIM_FITTED_ON) if summary["interim"]["passed"] else None
    )
    _write(summary, results_path)
    return summary


def describe(events: pd.DataFrame) -> dict[str, Any]:
    """Section 6: round 4 on its events and on round 3's alone, round 3 on round 3's, 2013 to 2021 against 2022 to
    2025. Round 3's events are round 4's without the option-window rows."""
    train, held = events[events["season"].isin(DESCRIBE_TRAIN_ENDS)], events[events["season"].isin(DESCRIBE_ENDS)]
    ordinary_train, ordinary_held = train[train["window"] == 0], held[held["window"] == 0]
    round4 = fit_calibrated_trees(train, ROUND4)
    on_ordinary = round4.predict(ordinary_held)
    return {
        "round4_all_events": judge_round4(train, held),
        "round4_ordinary_events": {"gate": asdict(judge_gate(on_ordinary, train, ordinary_held)),
                                   "subgroup": rookie_subgroup(on_ordinary, ordinary_held)},
        "round3_ordinary_events": judge_round4(ordinary_train, ordinary_held, ROUND3),
        "events": {"train": len(train), "described": len(held), "window_described": int(held["window"].sum())},
        "described_by_option_status": _rates(held, "option_status"),
    }  # fmt: skip


def _rates(frame: pd.DataFrame, column: str) -> dict[str, dict[str, float]]:
    return {str(k): {"events": len(g), "resigned": float(g["resigned"].mean())} for k, g in frame.groupby(column)}


def _core(inputs: PackInputs, record: GateRecord, features: FeatureSet) -> Core:
    choice = ResignChoice(True, draft_rounds(inputs.draft_picks), features)
    fits = fit_values(inputs, record.failed_positions, resign=choice)
    return build_core(inputs, fits, CASE_LAST_SLOT, live=True)


def case_reads(cores: Mapping[str, Core]) -> dict[str, Any]:
    """The named players' chance to re-sign and the two needs, as each round's 2027 pack reads them."""
    out: dict[str, Any] = {"players": [], "needs": []}
    for team, name in CASES:
        row: dict[str, Any] = {"team": team, "name": name}
        for label, core in cores.items():
            everyone = {**core.players, **core.pending}
            found = [k for k, p in everyone.items() if p.name == name and p.team == team]
            resign = core.resigns.get(found[0]) if found else None
            row[label] = None if resign is None else round(resign.probability, 3)
            if found and "worth" not in row:
                row["worth"] = round(everyone[found[0]].worth_by_season[0], 1)
        out["players"].append(row)
    for team, position in CASE_NEEDS:
        out["needs"].append({"team": team, "position": position,
                             **{label: round(core.teams[team].need[position], 3) for label, core in cores.items()}})  # fmt: skip
    return out


def run_describe(conn: Connection, now: datetime, results_path: Path | None = None) -> dict[str, Any]:
    record = latest_record(conn)
    if record is None:
        raise ValueError("no gates record (draftsim/gates) is published; run `--task gates` first.")
    inputs = load_inputs(conn, DESCRIBE_DRAFT_YEAR, now)
    summary = describe(_events(inputs, [*DESCRIBE_TRAIN_ENDS, *DESCRIBE_ENDS]))
    summary["cases"] = case_reads({"round3": _core(inputs, record, ROUND3), "round4": _core(inputs, record, ROUND4)})
    _write(summary, results_path)
    return summary


def _write(summary: Mapping[str, Any], results_path: Path | None) -> None:
    if results_path is not None:
        results_path.write_text(json.dumps(summary, indent=2, sort_keys=True, default=float) + "\n")
