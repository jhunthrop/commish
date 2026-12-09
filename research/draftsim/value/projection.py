"""PROJECTION, SHRINKAGE AND AGE (preregistration 1.4) and the value gate (2.1).

Per position, a ridge of `V[t]` on the last three seasons' `V`, two age hinges and their products with
`V[t-1]`. The intercept is the pull toward the position's mean, the hinges the age curve. Later
seasons feed each projection back in. The gate is leave-one-season-out against `V[t-1]` alone.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import pandas as pd

from research.draftsim.value.teams_codes import POSITIONS

RIDGE_PENALTY: Final = 1.0
AGE_HINGES: Final = (27.0, 31.0)
FEATURES: Final = ("v1", "v2", "v3", "h1", "h2", "v1h1", "v1h2")
GATE_TARGETS: Final = tuple(range(2015, 2026))
TRAIN_TARGETS: Final = tuple(range(2014, 2026))
GATE_MIN_FOLDS_WON: Final = 6


@dataclass(frozen=True)
class RidgeFit:
    """A fitted ridge: standardization, coefficients in standardized units, the intercept."""

    means: tuple[float, ...]
    scales: tuple[float, ...]
    coefficients: tuple[float, ...]
    intercept: float
    n: int

    def predict(self, features: np.ndarray) -> np.ndarray:
        standardized = (features - np.asarray(self.means)) / np.asarray(self.scales)
        return np.asarray(standardized @ np.asarray(self.coefficients) + self.intercept, dtype=float)

    def payload(self) -> dict[str, Any]:
        return {"features": list(FEATURES), "means": list(self.means), "scales": list(self.scales),
                "coefficients": list(self.coefficients), "intercept": self.intercept, "n": self.n}  # fmt: skip

    @staticmethod
    def from_payload(payload: Mapping[str, Any]) -> "RidgeFit":
        return RidgeFit(tuple(payload["means"]), tuple(payload["scales"]), tuple(payload["coefficients"]),
                        float(payload["intercept"]), int(payload["n"]))  # fmt: skip


def fit_ridge(features: np.ndarray, target: np.ndarray, penalty: float = RIDGE_PENALTY) -> RidgeFit:
    means = features.mean(axis=0)
    scales = features.std(axis=0)
    scales = np.where(scales > 0, scales, 1.0)
    standardized = (features - means) / scales
    centered = target - target.mean()
    gram = standardized.T @ standardized + penalty * np.eye(standardized.shape[1])
    coefficients = np.linalg.solve(gram, standardized.T @ centered)
    return RidgeFit(
        tuple(float(x) for x in means), tuple(float(x) for x in scales),
        tuple(float(x) for x in coefficients), float(target.mean()), len(target),
    )  # fmt: skip


def feature_matrix(v1: np.ndarray, v2: np.ndarray, v3: np.ndarray, age: np.ndarray) -> np.ndarray:
    young, old = AGE_HINGES
    h1 = np.maximum(0.0, age - young)
    h2 = np.maximum(0.0, age - old)
    return np.column_stack([v1, v2, v3, h1, h2, v1 * h1, v1 * h2])


def pairs(values: pd.DataFrame, targets: Iterable[int]) -> pd.DataFrame:
    """One row per player and target season `t` he has history for: `pos` (his latest before `t`),
    `v1..v3`, `age` at `t`, `y` = `V[t]` (0 when he took no snap), `base_qualifies`."""
    by_key = values.set_index(["player_id", "season"])
    v = by_key["V"]
    rows: list[dict[str, Any]] = []
    for target in targets:
        prior = values[values["season"].isin((target - 1, target - 2))].sort_values("season")
        latest = prior.groupby("player_id").tail(1)
        for record in latest.to_dict("records"):
            player = record["player_id"]
            v1 = float(v.get((player, target - 1), 0.0))
            v2 = float(v.get((player, target - 2), 0.0))
            if v1 <= 0 and v2 <= 0:
                continue
            rows.append({
                "player_id": player, "target": target, "pos": record["pos"],
                "v1": v1, "v2": v2, "v3": float(v.get((player, target - 3), 0.0)),
                "age": float(record["age"]) + (target - int(record["season"])),
                "y": float(v.get((player, target), 0.0)),
                "base_qualifies": bool(record["season"] == target - 1 and record["qualifies"]),
            })  # fmt: skip
    return pd.DataFrame(rows)


def _matrix(frame: pd.DataFrame) -> np.ndarray:
    return feature_matrix(*(frame[c].to_numpy(float) for c in ("v1", "v2", "v3", "age")))


def fit_positions(training: pd.DataFrame) -> dict[str, RidgeFit]:
    return {
        str(pos): fit_ridge(_matrix(group), group["y"].to_numpy(float))
        for pos, group in training.groupby("pos")
        if str(pos) in POSITIONS
    }


@dataclass(frozen=True)
class PositionGate:
    position: str
    n: int
    model_rmse: float
    baseline_rmse: float
    folds_won: int
    folds: int
    passed: bool


def _rmse(errors: np.ndarray) -> float:
    return float(np.sqrt(np.mean(errors**2))) if len(errors) else float("nan")


def value_gate(all_pairs: pd.DataFrame, targets: Sequence[int] = GATE_TARGETS) -> dict[str, PositionGate]:
    """Leave-one-season-out per position: the model against `V[t-1]` alone (preregistration 2.1)."""
    model_errors: dict[str, list[np.ndarray]] = {}
    base_errors: dict[str, list[np.ndarray]] = {}
    won: dict[str, int] = {}
    for target in targets:
        fits = fit_positions(all_pairs[all_pairs["target"] != target])
        judged = all_pairs[(all_pairs["target"] == target) & all_pairs["base_qualifies"]]
        for pos, group in judged.groupby("pos"):
            fit = fits.get(str(pos))
            if fit is None:
                continue
            truth = group["y"].to_numpy(float)
            model = fit.predict(_matrix(group)) - truth
            base = group["v1"].to_numpy(float) - truth
            model_errors.setdefault(str(pos), []).append(model)
            base_errors.setdefault(str(pos), []).append(base)
            won[str(pos)] = won.get(str(pos), 0) + int(_rmse(model) < _rmse(base))
    gates: dict[str, PositionGate] = {}
    for pos in POSITIONS:
        if pos not in model_errors:
            gates[pos] = PositionGate(pos, 0, float("nan"), float("nan"), 0, 0, passed=False)
            continue
        model_rmse = _rmse(np.concatenate(model_errors[pos]))
        base_rmse = _rmse(np.concatenate(base_errors[pos]))
        folds = len(model_errors[pos])
        n = sum(len(e) for e in model_errors[pos])
        passed = model_rmse < base_rmse and won[pos] >= GATE_MIN_FOLDS_WON
        gates[pos] = PositionGate(pos, n, model_rmse, base_rmse, won[pos], folds, passed)
    return gates


def project_forward(fit: RidgeFit, history: Sequence[float], age: float, seasons: int) -> list[float]:
    """`V` for the next `seasons` seasons from `history` (most recent first, three long) and the age at
    the first of them, each projection fed back in as the next season's `V[t-1]`."""
    v1, v2, v3 = [*history, 0.0, 0.0, 0.0][:3]
    out: list[float] = []
    for step in range(seasons):
        row = feature_matrix(np.array([v1]), np.array([v2]), np.array([v3]), np.array([age + step]))
        projected = max(0.0, float(fit.predict(row)[0]))
        out.append(projected)
        v1, v2, v3 = projected, v1, v2
    return out
