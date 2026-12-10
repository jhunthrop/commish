"""PROJECTION, SHRINKAGE AND AGE (preregistration 1.4) and the value gate (2.1).

Per position, a ridge of `V[t]` on the last three seasons' `V`, two age hinges and their products with
`V[t-1]`. The intercept is the pull toward the position's mean, the hinges the age curve. Later
seasons feed each projection back in. The gate is leave-one-season-out against `V[t-1]` alone.

QB worth round 2 (Lane 327) adds a second feature set a position may take: per-game `V` for the history,
the in-progress season's shrunk toward the season before's, and the games share as its own feature.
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
# QB worth round 2: per-game V for the history and the games share as its own feature (the target stays V).
AVAILABILITY_FEATURES: Final = ("pv1", "pv2", "pv3", "h1", "h2", "pv1h1", "pv1h2", "g1")
GATE_TARGETS: Final = tuple(range(2015, 2026))
TRAIN_TARGETS: Final = tuple(range(2014, 2026))
GATE_MIN_FOLDS_WON: Final = 6
# The in-progress season's per-game V is shrunk toward the season before's by k / (k + games), k in games.
PARTIAL_SEASON_GAMES: Final = 6.0
HISTORY: Final = 3


@dataclass(frozen=True)
class RidgeFit:
    """A fitted ridge: standardization, coefficients in standardized units, the intercept, its features."""

    means: tuple[float, ...]
    scales: tuple[float, ...]
    coefficients: tuple[float, ...]
    intercept: float
    n: int
    features: tuple[str, ...] = FEATURES

    def predict(self, features: np.ndarray) -> np.ndarray:
        standardized = (features - np.asarray(self.means)) / np.asarray(self.scales)
        return np.asarray(standardized @ np.asarray(self.coefficients) + self.intercept, dtype=float)

    @property
    def availability(self) -> bool:
        return self.features == AVAILABILITY_FEATURES

    @property
    def mean_games_share(self) -> float:
        """The training pairs' mean games share, the availability a fed-back season assumes."""
        return self.means[self.features.index("g1")]

    def payload(self) -> dict[str, Any]:
        return {"features": list(self.features), "means": list(self.means), "scales": list(self.scales),
                "coefficients": list(self.coefficients), "intercept": self.intercept, "n": self.n}  # fmt: skip

    @staticmethod
    def from_payload(payload: Mapping[str, Any]) -> "RidgeFit":
        return RidgeFit(tuple(payload["means"]), tuple(payload["scales"]), tuple(payload["coefficients"]),
                        float(payload["intercept"]), int(payload["n"]),
                        tuple(payload.get("features", FEATURES)))  # fmt: skip


def fit_ridge(
    features: np.ndarray, target: np.ndarray, penalty: float = RIDGE_PENALTY, names: tuple[str, ...] = FEATURES
) -> RidgeFit:
    means = features.mean(axis=0)
    scales = features.std(axis=0)
    scales = np.where(scales > 0, scales, 1.0)
    standardized = (features - means) / scales
    centered = target - target.mean()
    gram = standardized.T @ standardized + penalty * np.eye(standardized.shape[1])
    coefficients = np.linalg.solve(gram, standardized.T @ centered)
    return RidgeFit(
        tuple(float(x) for x in means), tuple(float(x) for x in scales),
        tuple(float(x) for x in coefficients), float(target.mean()), len(target), names,
    )  # fmt: skip


def named_features(columns: Mapping[str, np.ndarray], names: Sequence[str]) -> np.ndarray:
    """The matrix of `names` from the base columns (`v1..v3`, `pv1..pv3`, `g1`, `age`): `h1`, `h2` are the
    age hinges, `<x>h1` and `<x>h2` the products of `<x>` with them."""
    young, old = AGE_HINGES
    hinges = {"h1": np.maximum(0.0, columns["age"] - young), "h2": np.maximum(0.0, columns["age"] - old)}
    out = []
    for name in names:
        if name in hinges:
            out.append(hinges[name])
        elif name[-2:] in hinges:
            out.append(columns[name[:-2]] * hinges[name[-2:]])
        else:
            out.append(columns[name])
    return np.column_stack(out)


def feature_matrix(v1: np.ndarray, v2: np.ndarray, v3: np.ndarray, age: np.ndarray) -> np.ndarray:
    """Round 1's features (1.4)."""
    return named_features({"v1": v1, "v2": v2, "v3": v3, "age": age}, FEATURES)


def per_game(v: float, games_share: float) -> float:
    """V over the games share (0 when he played no game)."""
    return v / games_share if games_share > 0 else 0.0


def shrink_partial(pv1: float, games: float, pv2: float, k: float = PARTIAL_SEASON_GAMES) -> float:
    """An in-progress season's per-game V shrunk toward the season before's by `k / (k + games)`."""
    return (games * pv1 + k * pv2) / (games + k)


@dataclass(frozen=True)
class History:
    """A player's last three seasons before a target: `V`, the games share, games, and whether the latest is in
    progress; most recent first."""

    v: tuple[float, float, float]
    games_share: tuple[float, float, float]
    games: float
    latest_in_progress: bool

    def per_game(self) -> tuple[float, float, float]:
        pv1, pv2, pv3 = (per_game(v, g) for v, g in zip(self.v, self.games_share, strict=True))
        if self.latest_in_progress and self.games_share[1] > 0:
            pv1 = shrink_partial(pv1, self.games, pv2)
        return pv1, pv2, pv3

    def columns(self) -> dict[str, float]:
        pv1, pv2, pv3 = self.per_game()
        v1, v2, v3 = self.v
        return {"v1": v1, "v2": v2, "v3": v3, "pv1": pv1, "pv2": pv2, "pv3": pv3, "g1": self.games_share[0]}


def history_of(lookup: Mapping[tuple[Any, int], tuple[float, float, float]], player: Any, target: int,
               in_progress: Mapping[int, bool]) -> History:  # fmt: skip
    """`lookup[(player, season)]` = (V, games share, games); seasons absent read 0."""
    rows = [lookup.get((player, target - k), (0.0, 0.0, 0.0)) for k in range(1, HISTORY + 1)]
    v = (rows[0][0], rows[1][0], rows[2][0])
    g = (rows[0][1], rows[1][1], rows[2][1])
    return History(v, g, rows[0][2], bool(in_progress.get(target - 1, False)))


def season_lookup(values: pd.DataFrame) -> tuple[dict[tuple[Any, int], tuple[float, float, float]], dict[int, bool]]:
    """Each player-season's (V, games share, games) and each season's in-progress flag."""
    lookup = {
        (player, int(season)): (float(v), float(g), float(n))
        for player, season, v, g, n in zip(
            values["player_id"], values["season"], values["V"], values["games_share"], values["games"], strict=True
        )
    }
    flags = values.groupby("season")["in_progress"].any()
    progress = {int(s): bool(p) for s, p in zip(flags.index, flags.to_numpy(), strict=True)}
    return lookup, progress


def pairs(values: pd.DataFrame, targets: Iterable[int]) -> pd.DataFrame:
    """One row per player and target season `t` he has history for: `pos` (his latest before `t`),
    `v1..v3`, `pv1..pv3`, `g1`, `age` at `t`, `y` = `V[t]` (0 when he took no snap), `base_qualifies`."""
    lookup, progress = season_lookup(values)
    rows: list[dict[str, Any]] = []
    for target in targets:
        prior = values[values["season"].isin((target - 1, target - 2))].sort_values("season")
        latest = prior.groupby("player_id").tail(1)
        for record in latest.to_dict("records"):
            player = record["player_id"]
            history = history_of(lookup, player, target, progress)
            if history.v[0] <= 0 and history.v[1] <= 0:
                continue
            rows.append({
                "player_id": player, "target": target, "pos": record["pos"], **history.columns(),
                "age": float(record["age"]) + (target - int(record["season"])),
                "y": lookup.get((player, target), (0.0, 0.0, 0.0))[0],
                "base_qualifies": bool(record["season"] == target - 1 and record["qualifies"]),
            })  # fmt: skip
    return pd.DataFrame(rows)


def features_for(position: str, availability: frozenset[str]) -> tuple[str, ...]:
    return AVAILABILITY_FEATURES if position in availability else FEATURES


def _matrix(frame: pd.DataFrame, names: Sequence[str]) -> np.ndarray:
    columns = {c: frame[c].to_numpy(float) for c in ("v1", "v2", "v3", "pv1", "pv2", "pv3", "g1", "age")}
    return named_features(columns, names)


def fit_positions(training: pd.DataFrame, availability: frozenset[str] = frozenset()) -> dict[str, RidgeFit]:
    """A ridge per position; positions in `availability` on QB worth round 2's per-game features."""
    fits: dict[str, RidgeFit] = {}
    for pos, group in training.groupby("pos"):
        if str(pos) not in POSITIONS:
            continue
        names = features_for(str(pos), availability)
        fits[str(pos)] = fit_ridge(_matrix(group, names), group["y"].to_numpy(float), names=names)
    return fits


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


@dataclass(frozen=True)
class FoldErrors:
    """One position's errors in one held-out season: the model's and `V[t-1]`'s."""

    target: int
    model: np.ndarray
    base: np.ndarray


def fold_errors(
    all_pairs: pd.DataFrame, targets: Sequence[int] = GATE_TARGETS, availability: frozenset[str] = frozenset()
) -> dict[str, list[FoldErrors]]:
    """Leave-one-season-out per position (2.1): each held-out season's errors, fitted on every other."""
    out: dict[str, list[FoldErrors]] = {}
    for target in targets:
        fits = fit_positions(all_pairs[all_pairs["target"] != target], availability)
        judged = all_pairs[(all_pairs["target"] == target) & all_pairs["base_qualifies"]]
        for pos, group in judged.groupby("pos"):
            fit = fits.get(str(pos))
            if fit is None:
                continue
            truth = group["y"].to_numpy(float)
            model = fit.predict(_matrix(group, fit.features)) - truth
            out.setdefault(str(pos), []).append(FoldErrors(target, model, group["v1"].to_numpy(float) - truth))
    return out


def pooled_rmse(folds: Sequence[FoldErrors], *, base: bool = False) -> float:
    return _rmse(np.concatenate([f.base if base else f.model for f in folds]))


def value_gate(
    all_pairs: pd.DataFrame, targets: Sequence[int] = GATE_TARGETS, availability: frozenset[str] = frozenset()
) -> dict[str, PositionGate]:
    """Leave-one-season-out per position: the model against `V[t-1]` alone (preregistration 2.1)."""
    errors = fold_errors(all_pairs, targets, availability)
    gates: dict[str, PositionGate] = {}
    for pos in POSITIONS:
        folds = errors.get(pos)
        if not folds:
            gates[pos] = PositionGate(pos, 0, float("nan"), float("nan"), 0, 0, passed=False)
            continue
        model_rmse, base_rmse = pooled_rmse(folds), pooled_rmse(folds, base=True)
        won = sum(_rmse(f.model) < _rmse(f.base) for f in folds)
        n = sum(len(f.model) for f in folds)
        passed = model_rmse < base_rmse and won >= GATE_MIN_FOLDS_WON
        gates[pos] = PositionGate(pos, n, model_rmse, base_rmse, won, len(folds), passed)
    return gates


def project_forward(fit: RidgeFit, history: History, age: float, seasons: int) -> list[float]:
    """`V` for the next `seasons` seasons from `history` and the age at the first of them, each projection fed
    back in as the next season's `V[t-1]` (on per-game features, as per-game V at the fit's mean games share)."""
    columns = history.columns()
    out: list[float] = []
    for step in range(seasons):
        row = named_features({k: np.array([v]) for k, v in {**columns, "age": age + step}.items()}, fit.features)
        projected = max(0.0, float(fit.predict(row)[0]))
        out.append(projected)
        share = fit.mean_games_share if fit.availability else 1.0
        columns = {
            "v1": projected, "v2": columns["v1"], "v3": columns["v2"],
            "pv1": per_game(projected, share), "pv2": columns["pv1"], "pv3": columns["pv2"], "g1": share,
        }  # fmt: skip
    return out
