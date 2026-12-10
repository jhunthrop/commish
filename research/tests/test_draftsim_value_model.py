"""The on-field value and its projection (Lane 312, preregistration 1.3, 1.4, 2.1): share over the league's
mean club total, quality from shrunk z-scores, the ridge, the forward projection and the gate."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from research.draftsim.value.onfield import onfield_values, player_seasons_frame
from research.draftsim.value.projection import (
    GATE_TARGETS,
    History,
    feature_matrix,
    fit_ridge,
    pairs,
    project_forward,
    value_gate,
)

_STARTER_SHARE = 0.8
_AGE_AT_KICKOFF = 28.5
_AGE_TOLERANCE = 0.01


def _row(player: str, season: int, position: str, team: str, **kw: object) -> dict[str, object]:
    base: dict[str, object] = {
        "season": season, "player_id": player, "name": player, "position": position, "team": team, "games": 17,
        "offense_snaps": 0, "defense_snaps": 0, "st_snaps": 0, "team_offense_snaps": 1000,
        "team_defense_snaps": 1000, "team_st_snaps": 400, "birth_date": date(1996, 3, 1), "stats": {},
    }  # fmt: skip
    return {**base, **kw}


def test_share_and_quality_order_pass_rushers() -> None:
    rows = [
        _row("a", 2024, "DE", "KC", defense_snaps=800, stats={"def_sacks": 12, "def_qb_hits": 20}),
        _row("b", 2024, "DE", "BUF", defense_snaps=800, stats={"def_sacks": 2}),
        _row("c", 2024, "OLB", "KC", defense_snaps=200, stats={"def_sacks": 1}),
        _row("d", 2024, "LS", "KC", st_snaps=400),
    ]
    values = onfield_values(player_seasons_frame(rows)).set_index("player_id")
    value = {str(k): float(v) for k, v in values["V"].items()}
    assert values["pos"].to_dict()["a"] == "EDGE"
    assert float(values["share"].to_dict()["a"]) == pytest.approx(_STARTER_SHARE)
    assert value["a"] > value["b"] > value["c"]
    assert value["d"] == pytest.approx(1.0)  # a long snapper is his share, quality 1
    assert float(values["age"].to_dict()["a"]) == pytest.approx(_AGE_AT_KICKOFF, abs=_AGE_TOLERANCE)


def test_ridge_recovers_a_line() -> None:
    rng = np.random.default_rng(1)
    v1 = rng.uniform(0, 1, 400)
    age = rng.uniform(22, 35, 400)
    x = feature_matrix(v1, np.zeros(400), np.zeros(400), age)
    fit = fit_ridge(x, 0.1 + 0.7 * v1)
    assert np.allclose(fit.predict(x), 0.1 + 0.7 * v1, atol=0.01)
    history = History((1.0, 0.0, 0.0), (1.0, 0.0, 0.0), 17.0, latest_in_progress=False)
    assert project_forward(fit, history, 26.0, 3) == sorted(project_forward(fit, history, 26.0, 3), reverse=True)


def test_gate_prefers_a_mean_reverting_model() -> None:
    rng = np.random.default_rng(2)
    records = []
    for player in range(300):
        talent = rng.uniform(0.2, 0.8)
        for season in range(2012, 2026):
            records.append({"player_id": f"p{player}", "season": season, "pos": "WR",
                            "V": max(0.0, talent + rng.normal(0, 0.2)), "age": 25.0 + season - 2012,
                            "qualifies": True, "games": 17, "games_share": 1.0, "in_progress": False})  # fmt: skip
    gates = value_gate(pairs(pd.DataFrame(records), range(2014, 2026)))
    assert gates["WR"].passed
    assert gates["WR"].folds_won == len(GATE_TARGETS)
    assert not gates["QB"].passed  # no data is no pass
