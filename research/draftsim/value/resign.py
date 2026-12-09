"""THE RE-SIGN MODELS, THE GATE, THE FALLBACK AND THE NEW DEAL'S COST (Lane 318, re-sign preregistration 4 to 7;
Lane 320, round 2 preregistration 2 to 6).

`fit_trees` is round 2's primary model: fixed gradient-boosted trees, monotone in worth, snap shares and worth
rank. `fit_model` is round 1's L2 logistic regression (C = 1) on standardized numeric features and one-hot
position group and deal kind, now on round 2's features and descriptive only. `judge_gate` measures the Brier
skill against the training positions' base rates and the calibration slope on a holdout. `fit_fallback` is the
labeled fallback: position group x starter flag x worth rank band, each cell shrunk toward his position's rate
with three pseudo events. `fit_apy` prices the new deal as a share of the cap.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LinearRegression, LogisticRegression

from research.draftsim.value.resign_events import DEAL_KINDS, GROUPS

NUMERIC: Final = (
    "age", "age2", "v", "apy_share", "space_share", "tenure",
    "share", "share_prev", "starter", "guarantee_share", "first_round", "option", "rank",
)  # fmt: skip
LOGISTIC_C: Final = 1.0
MIN_SKILL: Final = 0.10
SLOPE_BAND: Final = (0.8, 1.2)
TREE_PARAMS: Final = MappingProxyType({
    "loss": "log_loss", "learning_rate": 0.05, "max_iter": 100, "max_leaf_nodes": 8, "min_samples_leaf": 80,
    "l2_regularization": 1.0, "early_stopping": False, "random_state": 0,
})  # fmt: skip
# Increasing in worth and snap shares, decreasing in the worth rank (a smaller rank is more worth).
MONOTONE: Final = MappingProxyType({"v": 1, "share": 1, "share_prev": 1, "rank": -1})
FALLBACK_PSEUDO_EVENTS: Final = 3.0
# Scaled worth rank band edges: top 10 x starters, then through 32 x starters, then the rest.
RANK_BAND_EDGES: Final = (10 / 32, 1.0)
_EPSILON: Final = 1e-6


def _one_hot(values: pd.Series, levels: Sequence[str]) -> np.ndarray:
    return np.column_stack([(values == level).to_numpy(float) for level in levels[1:]])


def _one_hot_all(values: pd.Series, levels: Sequence[str]) -> np.ndarray:
    return np.column_stack([(values == level).to_numpy(float) for level in levels])


def _numeric(frame: pd.DataFrame) -> np.ndarray:
    age = frame["age"].to_numpy(float)
    derived = {"age": age, "age2": age**2}
    return np.column_stack([derived[name] if name in derived else frame[name].to_numpy(float) for name in NUMERIC])


@dataclass(frozen=True)
class ResignModel:
    means: tuple[float, ...]
    scales: tuple[float, ...]
    coefficients: tuple[float, ...]
    intercept: float
    n: int

    @staticmethod
    def design(
        frame: pd.DataFrame, means: Sequence[float] | np.ndarray, scales: Sequence[float] | np.ndarray
    ) -> np.ndarray:
        numeric = (_numeric(frame) - np.asarray(means)) / np.asarray(scales)
        return np.column_stack([numeric, _one_hot(frame["group"], GROUPS), _one_hot(frame["kind"], DEAL_KINDS)])

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        logit = self.design(frame, self.means, self.scales) @ np.asarray(self.coefficients) + self.intercept
        return np.asarray(1.0 / (1.0 + np.exp(-logit)), dtype=float)

    def payload(self) -> dict[str, Any]:
        return {"numeric": list(NUMERIC), "groups": list(GROUPS), "kinds": list(DEAL_KINDS), "means": list(self.means),
                "scales": list(self.scales), "coefficients": list(self.coefficients), "intercept": self.intercept,
                "n": self.n}  # fmt: skip

    @staticmethod
    def from_payload(payload: Mapping[str, Any]) -> "ResignModel":
        return ResignModel(tuple(payload["means"]), tuple(payload["scales"]), tuple(payload["coefficients"]),
                           float(payload["intercept"]), int(payload["n"]))  # fmt: skip


def fit_model(train: pd.DataFrame) -> ResignModel:
    numeric = _numeric(train)
    means = numeric.mean(axis=0)
    scales = np.where(numeric.std(axis=0) > 0, numeric.std(axis=0), 1.0)
    x = ResignModel.design(train, means, scales)
    fit = LogisticRegression(C=LOGISTIC_C, solver="lbfgs", max_iter=5000).fit(x, train["resigned"].to_numpy(int))
    return ResignModel(
        tuple(float(m) for m in means), tuple(float(s) for s in scales),
        tuple(float(c) for c in fit.coef_[0]), float(fit.intercept_[0]), len(train),
    )  # fmt: skip


def position_rates(train: pd.DataFrame) -> dict[str, float]:
    return {str(pos): float(rate) for pos, rate in train.groupby("position")["resigned"].mean().items()}


@dataclass(frozen=True)
class GateResult:
    n_train: int
    n_holdout: int
    holdout_rate: float
    brier: float
    base_brier: float
    skill: float
    slope: float
    passed: bool


def calibration_slope(p: np.ndarray, y: np.ndarray) -> float:
    clipped = np.clip(p, _EPSILON, 1 - _EPSILON)
    logit = np.log(clipped / (1 - clipped)).reshape(-1, 1)
    return float(LogisticRegression(C=np.inf, max_iter=5000).fit(logit, y).coef_[0][0])


def judge_gate(predicted: np.ndarray, train: pd.DataFrame, holdout: pd.DataFrame) -> GateResult:
    """Brier skill against the training positions' rates (overall rate for a position it lacks) and the slope."""
    y = holdout["resigned"].to_numpy(int)
    rates = position_rates(train)
    overall = float(train["resigned"].mean())
    base = holdout["position"].map(lambda pos: rates.get(str(pos), overall)).to_numpy(float)
    brier = float(np.mean((predicted - y) ** 2))
    base_brier = float(np.mean((base - y) ** 2))
    skill = 1.0 - brier / base_brier
    slope = calibration_slope(predicted, y) if np.ptp(predicted) > 0 else 0.0
    passed = skill >= MIN_SKILL and SLOPE_BAND[0] <= slope <= SLOPE_BAND[1]
    return GateResult(len(train), len(holdout), float(y.mean()), brier, base_brier, skill, slope, passed)


@dataclass(frozen=True)
class TreeModel:
    """Round 2's primary model. Its payload describes it; the pack refits it in every build."""

    fit: HistGradientBoostingClassifier
    n: int

    @staticmethod
    def design(frame: pd.DataFrame) -> np.ndarray:
        return np.column_stack(
            [_numeric(frame), _one_hot_all(frame["group"], GROUPS), _one_hot_all(frame["kind"], DEAL_KINDS)]
        )

    @staticmethod
    def monotone() -> list[int]:
        return [MONOTONE.get(name, 0) for name in NUMERIC] + [0] * (len(GROUPS) + len(DEAL_KINDS))

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        return np.asarray(self.fit.predict_proba(self.design(frame))[:, 1], dtype=float)

    def payload(self) -> dict[str, Any]:
        return {"kind": "hist_gradient_boosting", "params": dict(TREE_PARAMS), "numeric": list(NUMERIC),
                "groups": list(GROUPS), "kinds": list(DEAL_KINDS), "monotone": dict(MONOTONE), "n": self.n}  # fmt: skip


def fit_trees(train: pd.DataFrame) -> TreeModel:
    model = HistGradientBoostingClassifier(**TREE_PARAMS, monotonic_cst=TreeModel.monotone())
    return TreeModel(model.fit(TreeModel.design(train), train["resigned"].to_numpy(int)), len(train))


Cell = tuple[str, int, int]  # position group, starter flag, worth rank band


def rank_band(rank: float) -> int:
    """0 for a scaled worth rank inside 10 x starters, 1 through 32 x starters, 2 past it."""
    return sum(rank > edge for edge in RANK_BAND_EDGES)


@dataclass(frozen=True)
class FallbackTable:
    position_rates: Mapping[str, float]
    overall_rate: float
    counts: Mapping[Cell, tuple[int, int]]  # events, re-signed

    @staticmethod
    def cell_of(row: pd.Series) -> Cell:
        return str(row["group"]), int(float(row["starter"]) > 0), rank_band(float(row["rank"]))

    def _rate(self, row: pd.Series) -> float:
        position = str(row["position"])
        if position not in self.position_rates:
            return self.overall_rate
        n, k = self.counts.get(self.cell_of(row), (0, 0))
        return (k + FALLBACK_PSEUDO_EVENTS * self.position_rates[position]) / (n + FALLBACK_PSEUDO_EVENTS)

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        return np.array([self._rate(row) for _, row in frame.iterrows()], dtype=float)

    def payload(self) -> dict[str, Any]:
        return {"position_rates": dict(self.position_rates), "overall_rate": self.overall_rate,
                "pseudo_events": FALLBACK_PSEUDO_EVENTS, "rank_band_edges": list(RANK_BAND_EDGES),
                "cells": [{"group": c[0], "starter": c[1], "rank_band": c[2], "events": n, "resigned": k}
                          for c, (n, k) in sorted(self.counts.items())]}  # fmt: skip


def fit_fallback(train: pd.DataFrame) -> FallbackTable:
    counts: dict[Cell, tuple[int, int]] = {}
    for _, row in train.iterrows():
        cell = FallbackTable.cell_of(row)
        n, k = counts.get(cell, (0, 0))
        counts[cell] = (n + 1, k + int(row["resigned"]))
    return FallbackTable(position_rates(train), float(train["resigned"].mean()), counts)


@dataclass(frozen=True)
class ApyModel:
    coefficients: tuple[float, ...]
    intercept: float
    floor: float
    n: int

    @staticmethod
    def design(frame: pd.DataFrame) -> np.ndarray:
        groups = _one_hot(frame["group"], GROUPS)
        v = frame["v"].to_numpy(float)
        age = frame["age"].to_numpy(float)
        return np.column_stack([groups, v, groups * v[:, None], age, age**2])

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        raw = self.design(frame) @ np.asarray(self.coefficients) + self.intercept
        return np.asarray(np.maximum(self.floor, raw), dtype=float)

    def payload(self) -> dict[str, Any]:
        return {"coefficients": list(self.coefficients), "intercept": self.intercept, "floor": self.floor, "n": self.n}


def _resigned_rows(rows: pd.DataFrame) -> pd.DataFrame:
    return rows[(rows["resigned"] == 1) & rows["next_apy_share"].notna()]


def fit_apy(rows: pd.DataFrame) -> ApyModel:
    """The new deal's APY share of the cap on the re-signed events in `rows`."""
    signed = _resigned_rows(rows)
    fit = LinearRegression().fit(ApyModel.design(signed), signed["next_apy_share"].to_numpy(float))
    return ApyModel(
        tuple(float(c) for c in fit.coef_), float(fit.intercept_), float(signed["next_apy_share"].min()), len(signed)
    )


def apy_mae(model: ApyModel, rows: pd.DataFrame) -> float:
    signed = _resigned_rows(rows)
    return float(np.mean(np.abs(model.predict(signed) - signed["next_apy_share"].to_numpy(float))))
