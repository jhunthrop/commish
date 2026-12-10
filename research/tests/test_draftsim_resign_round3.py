"""Re-sign round 3 (Lane 321, round 3 preregistration): the two-season starter read, the cross-fit isotonic trees,
Platt as a description, the reliability table and the gate summary."""

import numpy as np
import pandas as pd
import pytest

from research.draftsim.value.expiring import ResignChoice, fit_resign
from research.draftsim.value.load import ContractLine, ContractView
from research.draftsim.value.resign import (
    CALIBRATION_FOLDS,
    PROBABILITY_CLIP,
    RELIABILITY_BINS,
    CalibratedTrees,
    calibration_slope,
    fit_calibrated_trees,
    fit_fallback,
    fit_platt,
    fit_trees,
    reliability,
    season_blocks,
)
from research.draftsim.value.resign_events import labeled_events
from research.draftsim.value.resign_gate import PRIMARY, resign_gate
from research.draftsim.value.resign_reads import SeasonReads

_CAPS = dict.fromkeys(range(2010, 2032), 200_000_000.0)


def _row(player: str, season: int, team: str, snaps: int, v: float) -> dict[str, object]:
    return {"player_id": player, "season": season, "team": team, "pos": "QB", "position": "QB", "V": v,
            "share": snaps / 1000, "age": 28.0, "games": 17, "offense_snaps": snaps, "defense_snaps": 0,
            "st_snaps": 0, "team_offense_snaps": 1000, "team_defense_snaps": 1000, "team_st_snaps": 400}  # fmt: skip


def _injured_starter() -> pd.DataFrame:
    """Detroit's starter in 2019 who played little in 2020, when his backup took most of the snaps."""
    return pd.DataFrame([
        _row("00-1", 2019, "DET", 950, 0.9), _row("00-2", 2019, "DET", 50, 0.05),
        _row("00-1", 2020, "DET", 300, 0.3), _row("00-2", 2020, "DET", 700, 0.5),
    ])  # fmt: skip


def test_the_starter_flag_reads_either_of_the_last_two_seasons() -> None:
    reads = SeasonReads.of(_injured_starter())
    hurt, backup = reads.read("00-1", "QB", 2020), reads.read("00-2", "QB", 2020)
    assert hurt.starter
    assert (hurt.share, hurt.share_prev, hurt.share_max) == pytest.approx((0.3, 0.95, 0.95))
    assert backup.starter  # he started 2020
    assert not reads.read("00-2", "QB", 2019).starter  # 2018 has no row and 2019 was the starter's
    absent = reads.read("00-9", "QB", 2020)
    assert (absent.starter, absent.share_max) == (False, 0.0)


def test_events_carry_the_two_season_starter_and_the_larger_share() -> None:
    lines = {s: ContractLine(s, "DET", 1.0, 1.0, 0.0, 0.0, False) for s in range(2017, 2021)}
    deal = ContractView("a", "00-1", 1, "Player", "QB", "DET", 2017, 4, 10_000_000.0, None, False, lines, "UFA",
                        "Expired")  # fmt: skip
    event = labeled_events([deal], _injured_starter(), _CAPS, range(2013, 2026)).iloc[0]
    assert (event["starter"], event["share"], event["share_max"]) == pytest.approx((1.0, 0.3, 0.95))


def test_season_blocks_split_the_years_into_five_contiguous_blocks() -> None:
    assert season_blocks(range(2013, 2022)) == ((2013, 2014), (2015, 2016), (2017, 2018), (2019, 2020), (2021,))
    assert season_blocks(range(2013, 2026))[0] == (2013, 2014, 2015)
    assert CALIBRATION_FOLDS == 5  # noqa: PLR2004
    with pytest.raises(ValueError, match="calibration blocks"):
        season_blocks([2013, 2014, 2015, 2016])


def _synthetic(n: int, seed: int, season: int) -> pd.DataFrame:
    """Events whose truth is a steep logistic in worth: shallow trees read it too timidly."""
    rng = np.random.default_rng(seed)
    starter = rng.integers(0, 2, n).astype(float)
    v = rng.uniform(0, 1.2, n)
    age = rng.uniform(22, 34, n)
    logit = -4.5 + 8.0 * v + 1.0 * starter - 0.2 * (age - 27)
    resigned = (rng.uniform(0, 1, n) < 1 / (1 + np.exp(-logit))).astype(int)
    positions = rng.choice(["WR", "CB", "QB"], n)
    groups = {"WR": "WR", "CB": "DB", "QB": "QB"}
    return pd.DataFrame({
        "position": positions, "group": [groups[p] for p in positions],
        "kind": rng.choice(["veteran", "r1", "undrafted"], n), "age": age, "v": v,
        "apy_share": rng.uniform(0.003, 0.1, n), "space_share": rng.uniform(0, 0.3, n),
        "tenure": rng.integers(1, 8, n), "share": v * 0.8, "share_prev": v * 0.7, "share_max": v * 0.8,
        "starter": starter, "guarantee_share": rng.uniform(0, 0.2, n),
        "first_round": rng.integers(0, 2, n).astype(float), "option": 0.0, "rank": (1.3 - v) * 1.5,
        "resigned": resigned, "season": season + rng.integers(0, 9, n),
        "next_apy_share": np.where(resigned == 1, 0.005 + 0.05 * v, np.nan),
    })  # fmt: skip


def test_the_calibrated_trees_are_clipped_monotone_and_better_calibrated() -> None:
    train, holdout = _synthetic(4000, 1, 2013), _synthetic(2000, 2, 2022)
    calibrated = fit_calibrated_trees(train)
    assert isinstance(calibrated, CalibratedTrees)
    p = calibrated.predict(holdout)
    assert PROBABILITY_CLIP[0] <= p.min() <= p.max() <= PROBABILITY_CLIP[1]
    order = np.argsort(calibrated.trees.predict(holdout))
    assert np.all(np.diff(p[order]) >= 0.0)  # the calibrator keeps the trees' order
    y = holdout["resigned"].to_numpy(int)
    raw_slope = calibration_slope(fit_trees(train).predict(holdout), y)
    assert abs(calibration_slope(p, y) - 1.0) < abs(raw_slope - 1.0)
    payload = calibrated.payload()
    assert payload["calibrator"]["kind"] == "isotonic"
    assert payload["calibrator"]["clip"] == list(PROBABILITY_CLIP)
    assert payload["folds"] == [[2013, 2014], [2015, 2016], [2017, 2018], [2019, 2020], [2021]]
    assert len(payload["calibrator"]["x"]) == len(payload["calibrator"]["y"]) > 1


def test_platt_is_a_logistic_on_the_out_of_fold_logit() -> None:
    train, holdout = _synthetic(4000, 3, 2013), _synthetic(2000, 4, 2022)
    platt = fit_platt(train)
    p = platt.predict(holdout)
    assert 0.0 < p.min() <= p.max() < 1.0
    assert platt.payload()["calibrator"]["kind"] == "platt"


def test_reliability_has_ten_equal_width_bins() -> None:
    p = np.array([0.05, 0.05, 0.15, 0.95, 1.0])
    y = np.array([0, 1, 1, 1, 1])
    table = reliability(p, y)
    assert len(table) == RELIABILITY_BINS == 10  # noqa: PLR2004
    assert table[0] == {"low": 0.0, "high": 0.1, "events": 2, "mean_predicted": 0.05, "observed": 0.5}
    assert table[9]["events"] == 2  # 1.0 falls in the last bin  # noqa: PLR2004
    assert table[5] == {"low": 0.5, "high": 0.6, "events": 0, "mean_predicted": None, "observed": None}
    assert sum(int(b["events"] or 0) for b in table) == len(p)


def test_the_gate_judges_the_calibrated_trees_and_describes_the_rest() -> None:
    events = pd.concat([_synthetic(4000, 8, 2013), _synthetic(1500, 9, 2022).assign(season=2023)])
    summary = resign_gate(events)
    assert summary["primary"] == PRIMARY == "calibrated_trees"
    assert summary["passed"] is summary["gate"]["passed"]
    assert {"trees_uncalibrated", "platt", "fallback_on_holdout", "reliability", "fallback_reliability"} <= set(summary)
    assert summary["gate"]["n_holdout"] == 1500  # noqa: PLR2004
    assert len(summary["reliability"]) == RELIABILITY_BINS


def test_the_fallback_cells_read_the_two_season_starter() -> None:
    train = _synthetic(3000, 5, 2013)
    table = fit_fallback(train)
    one = train.head(1).assign(position="QB", group="QB", starter=1.0, rank=0.2)
    assert table.cell_of(one.iloc[0]) == ("QB", 1, 0)


def _league_events() -> tuple[list[ContractView], pd.DataFrame]:
    """Forty quarterbacks a season, 2011 to 2025, each on a one-season deal; the better half re-sign."""
    rng = np.random.default_rng(7)
    contracts: list[ContractView] = []
    rows: list[dict[str, object]] = []
    for season in range(2011, 2026):
        for k in range(40):
            player = f"00-{season}-{k}"
            v = float(rng.uniform(0, 1.2))
            team = f"T{k % 32}"
            rows.append(_row(player, season, team, int(1000 * min(v, 1.0)), v))
            line = {season: ContractLine(season, team, 1.0, 1.0, 0.0, 0.0, False)}
            contracts.append(ContractView(f"{player}:a", player, k, "P", "QB", team, season, 1, 1_000_000.0, None,
                                          False, line, "UFA", "Expired"))  # fmt: skip
            if rng.uniform() < v / 1.2:
                nxt = {season + 1: ContractLine(season + 1, team, 1.0, 1.0, 0.0, 0.0, False)}
                contracts.append(ContractView(f"{player}:b", player, k, "P", "QB", team, season + 1, 1, 2_000_000.0,
                                              None, False, nxt, "UFA", "Active"))  # fmt: skip
    return contracts, pd.DataFrame(rows)


def test_the_pack_fits_calibrated_trees_on_a_pass() -> None:
    contracts, values = _league_events()
    fits = fit_resign(contracts, values, _CAPS, 2027, ResignChoice(model=True, rounds={}))
    assert isinstance(fits.predictor, CalibratedTrees)
    assert fits.payload()["predictor"]["folds"][0] == [2013, 2014, 2015]
