"""Lane 331: worth in wins (research/draftsim/value/wins.py) and the free-agency share (free_agency.py)."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from research.draftsim.value.free_agency import SeasonShare, in_window, normalized, share_of, signings
from research.draftsim.value.load import ContractLine, ContractView
from research.draftsim.value.teams_codes import POSITIONS
from research.draftsim.value.wins import (
    WinsFit,
    club_results,
    contract_in_force,
    fit_pooled,
    fit_ridge,
    minimum_salary,
    price_of_win,
    starter_features,
)


def test_minimum_salary_reads_the_table_and_grows_past_it() -> None:
    assert minimum_salary(2024) == pytest.approx(795_000)
    assert minimum_salary(2032, cap_growth=1.1) == pytest.approx(1_065_000 * 1.1**2)
    with pytest.raises(ValueError, match="no minimum salary"):
        minimum_salary(2010)


def test_the_wins_line_is_war_times_the_cap_share_of_a_win() -> None:
    fit = WinsFit(dict.fromkeys(POSITIONS, 1.0) | {"QB": 2.0}, dict.fromkeys(POSITIONS, 0.5), 0.1, {})
    line = fit.line("QB")
    assert line.share(1.5) == pytest.approx(2.0 * (1.5 - 0.5) * 0.1)
    assert line.share(0.3) == 0.0  # below replacement is worth nothing
    assert fit.war("QB", 1.5) == pytest.approx(2.0)


def test_the_ridge_keeps_slopes_non_negative_and_shrinks_toward_the_pooled_one() -> None:
    rng = np.random.default_rng(1)
    x = rng.uniform(0, 2, size=(400, 3))
    y = 1.0 + x @ np.array([3.0, 1.0, -0.5]) + rng.normal(0, 0.1, 400)
    loose = fit_ridge(x, y, toward=1.0, penalty=1e-6)
    assert loose.slopes[0] == pytest.approx(3.0, abs=0.05)
    assert loose.slopes[2] == 0.0  # a negative coefficient is held at 0
    tight = fit_ridge(x, y, toward=1.0, penalty=1e9)
    assert all(s == pytest.approx(1.0, abs=1e-3) for s in tight.slopes)


def test_the_pooled_model_gives_every_position_one_slope() -> None:
    x = np.array([[1.0, 0.0], [0.0, 2.0], [1.0, 1.0]])
    pooled = fit_pooled(x, 2.0 * x.sum(axis=1) + 1.0)
    assert pooled.slopes == pytest.approx((2.0, 2.0))
    assert pooled.intercept == pytest.approx(1.0)


def test_club_results_read_margin_and_win_share_per_game() -> None:
    games = pd.DataFrame(
        [{"season": 2020, "home_team": "OAK", "away_team": "SD", "home_score": 20, "away_score": 10}] * 16
    )
    out = club_results(games).set_index("team")
    assert out.loc["LV", "pd_per_game"] == pytest.approx(10.0)
    assert out.loc["LAC", "win_share"] == 0.0


def test_starter_features_sum_each_positions_k_best() -> None:
    values = pd.DataFrame(
        [
            {"season": 2020, "team": "A", "pos": "QB", "V": 1.2},
            {"season": 2020, "team": "A", "pos": "QB", "V": 0.4},
            {"season": 2020, "team": "A", "pos": "WR", "V": 1.0},
            {"season": 2020, "team": "A", "pos": "WR", "V": 0.5},
        ]
    )
    row = starter_features(values).to_dict("index")[2020, "A"]
    assert row["QB"] == pytest.approx(1.2)
    assert row["WR"] == pytest.approx(1.5)
    assert row["K"] == pytest.approx(0.0)


def _contract(cid: str, signed: int, apy: float, seasons: dict[int, bool]) -> ContractView:
    lines = {s: ContractLine(s, "BUF", apy, apy, 0.0, 0.0, void) for s, void in seasons.items()}
    return ContractView(cid, "p1", 1, "Player One", "QB", "BUF", signed, len(seasons), apy, None, True, lines)


def test_the_contract_in_force_is_the_latest_signed_without_a_void_line() -> None:
    old = _contract("a", 2018, 1e6, {2019: False, 2020: False})
    new = _contract("b", 2020, 5e6, {2020: False, 2021: True})
    held = contract_in_force([old, new])
    assert held["p1", 2020].contract_id == "b"
    assert held["p1", 2019].contract_id == "a"
    assert ("p1", 2021) not in held


def test_a_win_costs_the_cap_above_a_minimum_roster_over_the_starters_war() -> None:
    values = pd.DataFrame([{"season": 2020, "team": "A", "pos": "QB", "V": 1.5}])
    prices = price_of_win(values, [2020], {2020: 200e6}, dict.fromkeys(POSITIONS, 1.0), dict.fromkeys(POSITIONS, 0.5))
    spend = 32 * (200e6 - 53 * 610_000)
    assert prices[2020]["dollars_per_win"] == pytest.approx(spend, rel=1e-6)
    assert prices[2020]["cap_share"] == pytest.approx(spend / 200e6)


def test_signings_read_each_mention_under_its_own_verb() -> None:
    rows = [
        {"date": "2021-06-02T07:00Z", "team": {"abbreviation": "WSH"},
         "description": "Signed WR A.J. Green and TE Mo Alie-Cox. Released LB Joe Smith."},
        {"date": "2021-06-02T07:00Z", "team": {"abbreviation": "LAR"},
         "description": "Signed QB Ben Ace to a contract extension."},
        {"date": "2021-06-03T07:00Z", "team": {"abbreviation": "KC"},
         "description": "Agreed to terms with CB Le'Veon Bell Jr."},
    ]  # fmt: skip
    found = [(s.team, s.name) for s in signings(rows)]
    assert found == [("WAS", "A.J. Green"), ("WAS", "Mo Alie-Cox"), ("KC", "Le'Veon Bell Jr")]


def test_names_normalize_without_punctuation_or_suffixes() -> None:
    assert normalized("Le'Veon Bell Jr.") == normalized("LeVeon Bell") == "leveonbell"


def test_the_window_runs_april_1_to_september_30() -> None:
    assert in_window(date(2020, 4, 1), 2020)
    assert in_window(date(2020, 9, 30), 2020)
    assert not in_window(date(2020, 3, 31), 2020)


def test_the_share_is_pooled_dollars_over_pooled_space() -> None:
    seasons = [SeasonShare(2020, 1, 1, 10.0, 100.0), SeasonShare(2021, 1, 1, 30.0, 100.0)]
    assert share_of(seasons) == pytest.approx(0.2)
    assert share_of([]) == 1.0
