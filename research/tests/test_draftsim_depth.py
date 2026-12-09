"""Depth by snap share (Lane 318, preregistration section 10): each slot's mean share of its phase, weights
relative to the first starter, starters within ten points keeping weight 1."""

from typing import Any

import pandas as pd
import pytest

from research.draftsim.value.depth import DEPTH_BACKUPS, depth_seasons, fit_depth
from research.draftsim.value.teams_codes import POSITIONS, STARTERS

_TEAM_SNAPS = 1000


def _row(team: str, position: str, offense: int = 0, defense: int = 0, games: int = 0) -> dict[str, Any]:
    return {"season": 2024, "player_id": f"{team}-{position}-{offense}-{defense}-{games}", "position": position,
            "team": team, "games": games, "offense_snaps": offense, "defense_snaps": defense, "st_snaps": 0,
            "team_offense_snaps": _TEAM_SNAPS, "team_defense_snaps": _TEAM_SNAPS, "team_st_snaps": _TEAM_SNAPS}  # fmt: skip


def _frame() -> pd.DataFrame:
    rows = []
    for team in ("AAA", "BBB"):
        rows += [_row(team, "WR", offense=x) for x in (900, 850, 600, 300)]
        rows += [_row(team, "QB", offense=x) for x in (1000, 20)]
        rows += [_row(team, "K", games=x) for x in (17,)]
        rows += [_row(team, "RB", offense=17)]  # every club-season has its kicker's games as the phase's top
    return pd.DataFrame(rows)


def test_the_window_is_the_five_complete_seasons_before_the_last() -> None:
    assert list(depth_seasons(2027)) == [2021, 2022, 2023, 2024, 2025]


def test_slots_cover_the_starters_and_three_backups() -> None:
    table = fit_depth(_frame(), [2024])
    assert set(table.weights) == set(POSITIONS)
    for pos in POSITIONS:
        assert len(table.weights[pos]) == STARTERS[pos] + DEPTH_BACKUPS


def test_rotation_starters_keep_weight_one_and_backups_count() -> None:
    wr = fit_depth(_frame(), [2024]).weights["WR"]
    assert wr[0] == 1.0
    assert wr[1] == 1.0  # 0.85 is within ten points of 0.90
    assert wr[2] == pytest.approx(0.6 / 0.9)
    assert wr[3] == pytest.approx(0.3 / 0.9)
    assert wr[4] == 0.0


def test_quarterback_backups_are_near_zero() -> None:
    qb = fit_depth(_frame(), [2024]).weights["QB"]
    assert qb[0] == 1.0
    assert qb[1] == pytest.approx(0.02)


def test_kickers_read_games() -> None:
    assert fit_depth(_frame(), [2024]).shares["K"][0] == pytest.approx(1.0)


def test_an_empty_window_is_refused() -> None:
    with pytest.raises(ValueError, match="no player seasons"):
        fit_depth(_frame(), [2019])
