"""WORTH IN WINS, PRICED BY A WIN'S COST UNDER THE CAP (Lane 331,
docs/research/2026-12-10-nfl-draft-wins-worth-preregistration.md section 2).

Wins per V by position from club-seasons' point differential on their starters' summed V (ridge-shrunk toward a
pooled coefficient, non-negative, validated leave one season out), replacement V from near-minimum players who
started, and dollars per win from the league's cap spending above a minimum roster over its starters' wins above
replacement. A position's worth is then a line in a share of the cap, `max(0, a + b x V)`, so it runs wherever
the dollar line ran: veterans, prospects, slots and future picks.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

import numpy as np
import pandas as pd
from scipy.optimize import nnls

from research.draftsim.value.load import ContractView
from research.draftsim.value.money import DollarLine
from research.draftsim.value.onfield import PHASE_OF
from research.draftsim.value.teams_codes import POSITION_GROUPS, POSITIONS, STARTERS, current_team_code

FIRST_SEASON: Final = 2013
LAST_SEASON: Final = 2025
RIDGE_PENALTY: Final = 100.0
SEASON_GAMES: Final = 17
ROSTER_SIZE: Final = 53
CLUBS: Final = 32
NEAR_MINIMUM: Final = 1.5
START_GAMES: Final = 4.0
MIN_REPLACEMENT_ROWS: Final = 20
PRICE_SEASONS: Final = 3
COMPLETE_GAMES: Final = 16
# The league minimum for a player with no credited season, $M (the 2011 and 2020 agreements).
MINIMUM_SALARY: Final = MappingProxyType({
    2013: 0.42, 2014: 0.42, 2015: 0.435, 2016: 0.45, 2017: 0.465, 2018: 0.48, 2019: 0.495, 2020: 0.61,
    2021: 0.66, 2022: 0.705, 2023: 0.75, 2024: 0.795, 2025: 0.84, 2026: 0.885, 2027: 0.93, 2028: 0.975,
    2029: 1.02, 2030: 1.065,
})  # fmt: skip
_MILLION: Final = 1_000_000.0
POOLED: Final = "pooled"
BY_POSITION: Final = "position"


def minimum_salary(season: int, cap_growth: float = 1.0) -> float:
    """The season's minimum in dollars; past the table, the last one grown by the cap growth."""
    last = max(MINIMUM_SALARY)
    if season in MINIMUM_SALARY:
        return MINIMUM_SALARY[season] * _MILLION
    if season < min(MINIMUM_SALARY):
        raise ValueError(f"no minimum salary is named for {season}.")
    return MINIMUM_SALARY[last] * _MILLION * cap_growth ** (season - last)


# --- club-seasons ---


def club_results(games: pd.DataFrame) -> pd.DataFrame:
    """`season`, `team`, `games`, `pd_per_game`, `win_share` from regular-season scores, complete seasons only."""
    played = games.dropna(subset=["home_score", "away_score"])
    rows = []
    for g in played.to_dict("records"):
        home, away = float(g["home_score"]), float(g["away_score"])
        win = 0.5 if home == away else float(home > away)
        season = int(g["season"])
        rows.append((season, current_team_code(str(g["home_team"])), home - away, win))
        rows.append((season, current_team_code(str(g["away_team"])), away - home, 1.0 - win))
    frame = pd.DataFrame(rows, columns=["season", "team", "margin", "win"])
    out = frame.groupby(["season", "team"], as_index=False).agg(
        games=("win", "size"), pd_per_game=("margin", "mean"), win_share=("win", "mean")
    )
    complete = out.groupby("season")["games"].min()
    return out[out["season"].isin(complete[complete >= COMPLETE_GAMES].index)].reset_index(drop=True)


def starters(values: pd.DataFrame) -> pd.DataFrame:
    """Each club-season's starters: its `k` players with the largest `V` at each position."""
    ranked = values.sort_values("V", ascending=False)
    parts = [ranked[ranked["pos"] == pos].groupby(["season", "team"]).head(STARTERS[pos]) for pos in POSITIONS]
    return pd.concat(parts, ignore_index=True)


def starter_features(values: pd.DataFrame) -> pd.DataFrame:
    """Per club-season (index `season`, `team`), each position's starters' summed `V`."""
    table = starters(values).pivot_table(index=["season", "team"], columns="pos", values="V", aggfunc="sum")
    return table.reindex(columns=list(POSITIONS)).fillna(0.0)


def club_frame(values: pd.DataFrame, games: pd.DataFrame, seasons: Sequence[int]) -> pd.DataFrame:
    """The fit's rows: club results joined to the starters' features, in `seasons`."""
    results = club_results(games)
    results = results[results["season"].isin(seasons)]
    features = starter_features(values[values["season"].isin(seasons)]).reset_index()
    return results.merge(features, on=["season", "team"], how="inner").reset_index(drop=True)


# --- the fits (2.1) ---


@dataclass(frozen=True)
class Linear:
    intercept: float
    slopes: tuple[float, ...]  # one per position, in POSITIONS order

    def predict(self, x: np.ndarray) -> np.ndarray:
        return self.intercept + x @ np.asarray(self.slopes)


def fit_pooled(x: np.ndarray, y: np.ndarray) -> Linear:
    """`y = a + c x (row sum)`, `c` at 0 or more; every position takes `c`."""
    total = x.sum(axis=1)
    if float(np.var(total)) == 0.0:
        return Linear(float(y.mean()), (0.0,) * x.shape[1])
    slope, intercept = np.polyfit(total, y, 1)
    if slope < 0:
        return Linear(float(y.mean()), (0.0,) * x.shape[1])
    return Linear(float(intercept), (float(slope),) * x.shape[1])


def fit_ridge(x: np.ndarray, y: np.ndarray, toward: float, penalty: float = RIDGE_PENALTY) -> Linear:
    """Non-negative slopes shrunk toward `toward` with `penalty`, the intercept free (centred rows)."""
    x_mean, y_mean = x.mean(axis=0), float(y.mean())
    k = x.shape[1]
    design = np.vstack([x - x_mean, np.sqrt(penalty) * np.eye(k)])
    target = np.concatenate([y - y_mean, np.full(k, np.sqrt(penalty) * toward)])
    slopes, _residual = nnls(design, target)
    return Linear(float(y_mean - x_mean @ slopes), tuple(float(s) for s in slopes))


def _xy(rows: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    return rows[list(POSITIONS)].to_numpy(dtype=float), rows["pd_per_game"].to_numpy(dtype=float)


def _both(rows: pd.DataFrame) -> tuple[Linear, Linear]:
    x, y = _xy(rows)
    pooled = fit_pooled(x, y)
    return pooled, fit_ridge(x, y, pooled.slopes[0])


def _rmse(errors: Sequence[float]) -> float:
    return float(np.sqrt(np.mean(np.square(errors)))) if errors else 0.0


@dataclass(frozen=True)
class Validation:
    pooled_rmse: float
    position_rmse: float
    folds: tuple[dict[str, float], ...]

    @property
    def position_ships(self) -> bool:
        return self.position_rmse < self.pooled_rmse


def validate(rows: pd.DataFrame) -> Validation:
    """Leave one season out: both models fit on the other seasons, predicting the held-out one."""
    pooled_errors: list[float] = []
    position_errors: list[float] = []
    folds: list[dict[str, float]] = []
    for season in sorted(rows["season"].unique()):
        train, test = rows[rows["season"] != season], rows[rows["season"] == season]
        pooled, ridge = _both(train)
        x, y = _xy(test)
        p_err, r_err = list(y - pooled.predict(x)), list(y - ridge.predict(x))
        pooled_errors += p_err
        position_errors += r_err
        folds.append({"season": int(season), "pooled_rmse": round(_rmse(p_err), 4),
                      "position_rmse": round(_rmse(r_err), 4), "rows": len(test)})  # fmt: skip
    return Validation(_rmse(pooled_errors), _rmse(position_errors), tuple(folds))


def points_to_wins(rows: pd.DataFrame) -> float:
    """`β`: win share per game on point differential per game."""
    slope, _intercept = np.polyfit(rows["pd_per_game"].astype(float), rows["win_share"].astype(float), 1)
    return float(slope)


# --- replacement (2.2) ---


def contract_in_force(contracts: Sequence[ContractView]) -> dict[tuple[str, int], ContractView]:
    """Per player and season, the contract with a non-void line that season, the latest signed."""
    out: dict[tuple[str, int], ContractView] = {}
    for contract in contracts:
        if contract.player_id is None:
            continue
        for season, line in contract.lines.items():
            if line.void:
                continue
            held = out.get((contract.player_id, season))
            if held is None or (contract.year_signed, contract.apy) > (held.year_signed, held.apy):
                out[contract.player_id, season] = contract
    return out


def start_games(values: pd.DataFrame, results: pd.DataFrame) -> pd.Series:
    """Full games' worth of phase snaps (games for K and P): the store's stand-in for games started."""
    club_games = results.set_index(["season", "team"])["games"]
    games = pd.Series(
        [club_games.get((int(s), str(t)), np.nan) for s, t in zip(values["season"], values["team"], strict=True)],
        index=values.index,
        dtype=float,
    )
    phase = values["pos"].map(PHASE_OF)
    out = values["games"].astype(float).copy()
    for name, own, club in (
        ("offense", "offense_snaps", "team_offense_snaps"),
        ("defense", "defense_snaps", "team_defense_snaps"),
        ("st", "st_snaps", "team_st_snaps"),
    ):
        per_game = values[club].astype(float) / games
        snaps = values[own].astype(float) / per_game.where(per_game > 0)
        out = out.where(phase != name, snaps)
    return out.fillna(0.0)


@dataclass(frozen=True)
class Replacement:
    level: Mapping[str, float]
    rows: Mapping[str, int]
    pooled: frozenset[str]


def replacement_levels(
    values: pd.DataFrame, results: pd.DataFrame, contracts: Sequence[ContractView], seasons: Sequence[int]
) -> Replacement:
    """Mean `V` of near-minimum players who started at least four games, by position (group when thin)."""
    frame = values[values["season"].isin(seasons)].copy()
    frame["starts"] = start_games(frame, results)
    in_force = contract_in_force(contracts)
    apys = [
        c.apy if (c := in_force.get((str(p), int(s)))) is not None else np.nan
        for p, s in zip(frame["player_id"], frame["season"], strict=True)
    ]
    cutoff = [NEAR_MINIMUM * minimum_salary(int(s)) for s in frame["season"]]
    frame["near_minimum"] = np.asarray(apys, dtype=float) <= np.asarray(cutoff)
    chosen = frame[frame["near_minimum"] & (frame["starts"] >= START_GAMES)]
    by_pos = {pos: chosen.loc[chosen["pos"] == pos, "V"].astype(float) for pos in POSITIONS}
    level: dict[str, float] = {}
    rows: dict[str, int] = {}
    pooled: set[str] = set()
    for pos in POSITIONS:
        sample = by_pos[pos]
        rows[pos] = len(sample)
        if len(sample) < MIN_REPLACEMENT_ROWS:
            pooled.add(pos)
            sample = pd.concat([by_pos[g] for g in POSITION_GROUPS[pos]])
        level[pos] = float(sample.mean()) if len(sample) else 0.0
    return Replacement(level, rows, frozenset(pooled))


# --- the whole fit ---


@dataclass(frozen=True)
class WinsFit:
    """Wins per V-point by position, replacement V, `d` (dollars per win over the cap) and what made them."""

    wins_per_v: Mapping[str, float]
    replacement: Mapping[str, float]
    cap_share_per_win: float
    report: Mapping[str, Any]

    def war(self, position: str, v: float) -> float:
        return self.wins_per_v[position] * max(0.0, v - self.replacement[position])

    def line(self, position: str) -> DollarLine:
        """2.3's worth as a share of the cap: `max(0, a + b x V)`."""
        b = self.wins_per_v[position] * self.cap_share_per_win
        return DollarLine(position, -b * self.replacement[position], b, 0.0, 0, pooled=False)

    def lines(self) -> dict[str, DollarLine]:
        return {pos: self.line(pos) for pos in POSITIONS}

    def payload(self) -> dict[str, Any]:
        return {"wins_per_v": dict(self.wins_per_v), "replacement": dict(self.replacement),
                "cap_share_per_win": self.cap_share_per_win, **self.report}  # fmt: skip


def season_war(starting: pd.DataFrame, wins_per_v: Mapping[str, float], replacement: Mapping[str, float]) -> pd.Series:
    """The starters' summed WAR per season."""
    war = [
        wins_per_v[str(p)] * max(0.0, float(v) - replacement[str(p)])
        for p, v in zip(starting["pos"], starting["V"], strict=True)
    ]
    return pd.Series(war, index=starting.index).groupby(starting["season"]).sum()


def price_of_win(
    values: pd.DataFrame,
    seasons: Sequence[int],
    caps: Mapping[int, float],
    wins_per_v: Mapping[str, float],
    replacement: Mapping[str, float],
) -> dict[int, dict[str, float]]:
    """2.3 per season: dollars per win and its share of the cap."""
    war = season_war(starters(values[values["season"].isin(seasons)]), wins_per_v, replacement)
    out: dict[int, dict[str, float]] = {}
    for season in seasons:
        spend = CLUBS * (caps[season] - ROSTER_SIZE * minimum_salary(season))
        total = float(war.get(season, 0.0))
        per_win = spend / total if total > 0 else 0.0
        out[season] = {"spend_above_minimum": spend, "war": round(total, 4), "dollars_per_win": round(per_win, 1),
                       "cap_share": per_win / caps[season]}  # fmt: skip
    return out


def fit_seasons(results: pd.DataFrame, draft_year: int) -> list[int]:
    """The complete regular seasons of 2013 to 2025 before the draft year."""
    complete = {int(s) for s in results["season"].unique()}
    return [s for s in range(FIRST_SEASON, min(LAST_SEASON, draft_year - 1) + 1) if s in complete]


def _coefficients(model: Linear) -> dict[str, float]:
    return {pos: round(c, 6) for pos, c in zip(POSITIONS, model.slopes, strict=True)}


def fit_wins(
    values: pd.DataFrame,
    games: pd.DataFrame,
    contracts: Sequence[ContractView],
    caps: Mapping[int, float],
    draft_year: int,
) -> WinsFit:
    """Section 2.1 to 2.3 from the value model's player seasons, the games, the contracts and the caps."""
    results = club_results(games)
    seasons = fit_seasons(results, draft_year)
    if len(seasons) < PRICE_SEASONS:
        raise ValueError(f"fewer than {PRICE_SEASONS} complete seasons before {draft_year}; wins cannot be fit.")
    rows = club_frame(values, games, seasons)
    pooled, ridge = _both(rows)
    validation = validate(rows)
    chosen = ridge if validation.position_ships else pooled
    beta = points_to_wins(rows)
    wins_per_v = {pos: c * beta * SEASON_GAMES for pos, c in zip(POSITIONS, chosen.slopes, strict=True)}
    replacement = replacement_levels(values, results, contracts, seasons)
    prices = price_of_win(values, seasons, caps, wins_per_v, replacement.level)
    priced = seasons[-PRICE_SEASONS:]
    share = float(np.mean([prices[s]["cap_share"] for s in priced]))
    report = {
        "model": BY_POSITION if validation.position_ships else POOLED,
        "seasons": seasons, "club_seasons": len(rows), "penalty": RIDGE_PENALTY, "beta": beta,
        "season_games": SEASON_GAMES, "pooled": {"intercept": pooled.intercept, "slope": pooled.slopes[0]},
        "position": {"intercept": ridge.intercept, "slopes": _coefficients(ridge)},
        "validation": {"pooled_rmse": validation.pooled_rmse, "position_rmse": validation.position_rmse,
                       "folds": list(validation.folds)},
        "replacement_rows": dict(replacement.rows), "replacement_pooled": sorted(replacement.pooled),
        "price_by_season": {str(s): v for s, v in prices.items()}, "price_seasons": priced,
        "near_minimum": NEAR_MINIMUM, "start_games": START_GAMES, "roster_size": ROSTER_SIZE,
    }  # fmt: skip
    return WinsFit(wins_per_v, replacement.level, share, report)
