"""THE RE-SIGN MODELS, THE GATE, THE FALLBACK AND THE NEW DEAL'S COST (Lane 318, re-sign preregistration 4 to 7;
Lane 320, round 2 preregistration 2 to 6; Lane 321, round 3 preregistration 2 to 6).

`fit_calibrated_trees` is round 3's primary model: round 2's fixed gradient-boosted trees (monotone in worth, snap
shares and worth rank), recalibrated by isotonic regression on out-of-fold scores over contiguous blocks of expiry
seasons, then refitted on every event and clipped. `fit_platt` is the named alternative calibrator, descriptive
only. `fit_trees` gives the uncalibrated trees. `reliability` is the 10-bin table. `judge_gate` measures the Brier
skill against the training positions' base rates and the calibration slope on a holdout. `fit_fallback` is the
labeled fallback: position group x starter flag x worth rank band, each cell shrunk toward his position's rate
with three pseudo events. `fit_apy` prices the new deal as a share of the cap. A `FeatureSet` names a round's inputs: `ROUND3` (the
default) and `ROUND4` (Lane 326, round 4 preregistration 3 and 4), which adds the rookie-deal reads, worth over the
position's starters' median and the option status one-hot in place of the exercised flag.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LinearRegression, LogisticRegression

from research.draftsim.value.resign_events import DEAL_KINDS, GROUPS, OPTION_LEVELS

NUMERIC: Final = (
    "age", "age2", "v", "apy_share", "space_share", "tenure",
    "share", "share_prev", "share_max", "starter", "guarantee_share", "first_round", "option", "rank",
)  # fmt: skip
MIN_SKILL: Final = 0.10
SLOPE_BAND: Final = (0.8, 1.2)
TREE_PARAMS: Final = MappingProxyType({
    "loss": "log_loss", "learning_rate": 0.05, "max_iter": 100, "max_leaf_nodes": 8, "min_samples_leaf": 80,
    "l2_regularization": 1.0, "early_stopping": False, "random_state": 0,
})  # fmt: skip
# Increasing in worth and snap shares, decreasing in the worth rank (a smaller rank is more worth).
MONOTONE: Final = MappingProxyType({"v": 1, "share": 1, "share_prev": 1, "share_max": 1, "rank": -1})
NUMERIC_ROUND4: Final = (
    *(name for name in NUMERIC if name != "option"), "rookie_deal", "draft_round", "seasons_since_draft", "worth_rel",
    "rookie_window",
)  # fmt: skip
MONOTONE_ROUND4: Final = MappingProxyType({**MONOTONE, "worth_rel": 1})
CALIBRATION_FOLDS: Final = 5
PROBABILITY_CLIP: Final = (0.01, 0.99)
RELIABILITY_BINS: Final = 10
FALLBACK_PSEUDO_EVENTS: Final = 3.0
# Scaled worth rank band edges: top 10 x starters, then through 32 x starters, then the rest.
RANK_BAND_EDGES: Final = (10 / 32, 1.0)
_EPSILON: Final = 1e-6


def _one_hot(values: pd.Series, levels: Sequence[str]) -> np.ndarray:
    return np.column_stack([(values == level).to_numpy(float) for level in levels[1:]])


def _one_hot_all(values: pd.Series, levels: Sequence[str]) -> np.ndarray:
    return np.column_stack([(values == level).to_numpy(float) for level in levels])


@dataclass(frozen=True)
class FeatureSet:
    """A round's tree inputs: numeric columns, their monotone constraints, and whether the option status enters
    as a one-hot."""

    round: int
    numeric: tuple[str, ...]
    monotone: Mapping[str, int]
    option_levels: tuple[str, ...] = ()
    window_events: bool = False  # its events include round 4's option-window events

    def design(self, frame: pd.DataFrame) -> np.ndarray:
        age = frame["age"].to_numpy(float)
        derived = {"age": age, "age2": age**2}
        numeric = [derived[name] if name in derived else frame[name].to_numpy(float) for name in self.numeric]
        blocks = [
            np.column_stack(numeric),
            _one_hot_all(frame["group"], GROUPS),
            _one_hot_all(frame["kind"], DEAL_KINDS),
        ]
        if self.option_levels:
            blocks.append(_one_hot_all(frame["option_status"], self.option_levels))
        return np.column_stack(blocks)

    def constraints(self) -> list[int]:
        return [self.monotone.get(name, 0) for name in self.numeric] + [0] * (
            len(GROUPS) + len(DEAL_KINDS) + len(self.option_levels)
        )

    def payload(self) -> dict[str, Any]:
        return {"round": self.round, "numeric": list(self.numeric), "monotone": dict(self.monotone),
                "groups": list(GROUPS), "kinds": list(DEAL_KINDS), "option_levels": list(self.option_levels),
                "window_events": self.window_events}  # fmt: skip


ROUND3: Final = FeatureSet(3, NUMERIC, MONOTONE)
ROUND4: Final = FeatureSet(4, NUMERIC_ROUND4, MONOTONE_ROUND4, OPTION_LEVELS, window_events=True)
FEATURE_SETS: Final = MappingProxyType({fs.round: fs for fs in (ROUND3, ROUND4)})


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


def _logit(p: np.ndarray) -> np.ndarray:
    clipped = np.clip(p, _EPSILON, 1 - _EPSILON)
    return np.asarray(np.log(clipped / (1 - clipped)), dtype=float)


def calibration_slope(p: np.ndarray, y: np.ndarray) -> float:
    logit = _logit(p).reshape(-1, 1)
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
    """Round 2's primary model on a round's inputs. Its payload describes it; the pack refits it in every build."""

    fit: HistGradientBoostingClassifier
    n: int
    features: FeatureSet = ROUND3

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        return np.asarray(self.fit.predict_proba(self.features.design(frame))[:, 1], dtype=float)

    def payload(self) -> dict[str, Any]:
        return {"kind": "hist_gradient_boosting", "params": dict(TREE_PARAMS), **self.features.payload(), "n": self.n}


def fit_trees(train: pd.DataFrame, features: FeatureSet = ROUND3) -> TreeModel:
    model = HistGradientBoostingClassifier(**TREE_PARAMS, monotonic_cst=features.constraints())
    return TreeModel(model.fit(features.design(train), train["resigned"].to_numpy(int)), len(train), features)


Folds = tuple[tuple[int, ...], ...]


def season_blocks(seasons: Sequence[int]) -> Folds:
    """The distinct expiry seasons in order, split into `CALIBRATION_FOLDS` contiguous blocks."""
    ordered = np.array(sorted(set(seasons)))
    if len(ordered) < CALIBRATION_FOLDS:
        raise ValueError(f"{len(ordered)} expiry seasons cannot make {CALIBRATION_FOLDS} calibration blocks.")
    return tuple(tuple(int(s) for s in block) for block in np.array_split(ordered, CALIBRATION_FOLDS))


def out_of_fold_scores(train: pd.DataFrame, features: FeatureSet = ROUND3) -> tuple[np.ndarray, Folds]:
    """Each event's tree score from trees fitted on the other season blocks."""
    seasons = train["season"].astype(int).to_numpy()
    folds = season_blocks(seasons.tolist())
    scores = np.full(len(train), np.nan)
    for block in folds:
        inside = np.isin(seasons, block)
        scores[inside] = fit_trees(train[~inside], features).predict(train[inside])
    return scores, folds


def _folds_payload(folds: Folds) -> list[list[int]]:
    return [list(block) for block in folds]


@dataclass(frozen=True)
class CalibratedTrees:
    """Round 3's primary model: the trees refitted on every event, their score through the isotonic calibrator
    fitted out of fold, clipped."""

    trees: TreeModel
    calibrator: IsotonicRegression
    folds: Folds

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        calibrated = self.calibrator.predict(self.trees.predict(frame))
        return np.asarray(np.clip(calibrated, *PROBABILITY_CLIP), dtype=float)

    def payload(self) -> dict[str, Any]:
        calibrator = {"kind": "isotonic", "clip": list(PROBABILITY_CLIP),
                      "x": [float(x) for x in self.calibrator.X_thresholds_],
                      "y": [float(y) for y in self.calibrator.y_thresholds_]}  # fmt: skip
        return {"trees": self.trees.payload(), "calibrator": calibrator, "folds": _folds_payload(self.folds)}


def fit_calibrated_trees(train: pd.DataFrame, features: FeatureSet = ROUND3) -> CalibratedTrees:
    scores, folds = out_of_fold_scores(train, features)
    calibrator = IsotonicRegression(increasing=True, out_of_bounds="clip", y_min=0.0, y_max=1.0)
    calibrator.fit(scores, train["resigned"].to_numpy(int))
    return CalibratedTrees(fit_trees(train, features), calibrator, folds)


@dataclass(frozen=True)
class PlattTrees:
    """The named alternative calibrator (descriptive only): a logistic on the logit of the out-of-fold scores."""

    trees: TreeModel
    coefficient: float
    intercept: float
    folds: Folds

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        logit = self.coefficient * _logit(self.trees.predict(frame)) + self.intercept
        return np.asarray(1.0 / (1.0 + np.exp(-logit)), dtype=float)

    def payload(self) -> dict[str, Any]:
        calibrator = {"kind": "platt", "coefficient": self.coefficient, "intercept": self.intercept}
        return {"trees": self.trees.payload(), "calibrator": calibrator, "folds": _folds_payload(self.folds)}


def fit_platt(train: pd.DataFrame) -> PlattTrees:
    scores, folds = out_of_fold_scores(train)
    x = _logit(scores).reshape(-1, 1)
    fit = LogisticRegression(C=np.inf, max_iter=5000).fit(x, train["resigned"].to_numpy(int))
    return PlattTrees(fit_trees(train), float(fit.coef_[0][0]), float(fit.intercept_[0]), folds)


Bin = dict[str, float | int | None]


def reliability(p: np.ndarray, y: np.ndarray) -> list[Bin]:
    """`RELIABILITY_BINS` equal-width bins of the prediction, the last closed: events, mean prediction, observed."""
    index = np.minimum((np.asarray(p) * RELIABILITY_BINS).astype(int), RELIABILITY_BINS - 1)
    table: list[Bin] = []
    for k in range(RELIABILITY_BINS):
        inside = index == k
        n = int(inside.sum())
        table.append({
            "low": k / RELIABILITY_BINS, "high": (k + 1) / RELIABILITY_BINS, "events": n,
            "mean_predicted": float(np.mean(p[inside])) if n else None,
            "observed": float(np.mean(y[inside])) if n else None,
        })  # fmt: skip
    return table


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
