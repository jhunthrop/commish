"""QB worth round 2 (Lane 327): who owns a sack, the two-rate QB quality, games share, per-game history with the
partial-season shrink, the three-column judgment and the gates record's `qb_worth`."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from research.draftsim.value.onfield import RATES, onfield_values, player_seasons_frame
from research.draftsim.value.projection import (
    AVAILABILITY_FEATURES,
    FoldErrors,
    History,
    fit_positions,
    pairs,
    project_forward,
    shrink_partial,
)
from research.draftsim.value.qb_round2 import Column, judge
from research.draftsim.value.qb_worth import (
    QB_SACK_SHARE,
    QbWorth,
    availability_for,
    candidate1_rates,
    rates_for,
    require_sack_yards,
)
from research.draftsim.value.results import GateRecord
from research.draftsim.value.sack_ownership import qb_share

_HALF = 0.5
_PARTIAL = 6.0


def _qb(
    player: str, season: int, team: str, games: int = 17, stats: dict[str, float] | None = None
) -> dict[str, object]:
    return {
        "season": season, "player_id": player, "name": player, "position": "QB", "team": team, "games": games,
        "offense_snaps": 60 * games, "defense_snaps": 0, "st_snaps": 0, "team_offense_snaps": 1000,
        "team_defense_snaps": 1000, "team_st_snaps": 400, "birth_date": date(1996, 3, 1), "stats": stats or {},
    }  # fmt: skip


def _filler(season: int, team: str, games: int) -> list[dict[str, object]]:
    return [{**_qb(f"{team}{season}{k}", season, team, games), "position": "WR"} for k in range(3)]


def test_qb_share_floors_and_clips() -> None:
    assert qb_share(0.3, 0.2) == pytest.approx(0.6)
    assert qb_share(0.9, 0.01) == pytest.approx(0.8)
    assert qb_share(-0.1, 0.4) == pytest.approx(0.2)
    assert qb_share(-0.1, -0.2) == pytest.approx(_HALF)


def test_candidate1_moves_a_sacked_passer_up_on_epa_and_down_on_sacks() -> None:
    sacked = {"attempts": 500.0, "sacks_suffered": 60.0, "sack_yards_lost": -400.0, "passing_epa": 20.0}
    clean = {"attempts": 500.0, "sacks_suffered": 20.0, "sack_yards_lost": -130.0, "passing_epa": 40.0}
    rows = [_qb("sacked", 2024, "LAC", stats=sacked), _qb("clean", 2024, "BUF", stats=clean)]
    frame = player_seasons_frame(rows)
    round1 = onfield_values(frame).set_index("player_id")["quality"]
    full = onfield_values(frame, rates_for(QbWorth.FULL)).set_index("player_id")["quality"]
    assert float(full["sacked"]) > float(round1["sacked"])  # the sacks' EPA no longer counts at full weight
    assert float(full["sacked"]) < float(full["clean"])


def test_rates_and_availability_by_choice() -> None:
    assert rates_for(QbWorth.ROUND1) is RATES
    assert rates_for(QbWorth.AVAILABILITY) is RATES
    weights = [r.weight for r in rates_for(QbWorth.FULL)["QB"]]
    assert weights == pytest.approx([1 - QB_SACK_SHARE, QB_SACK_SHARE])
    assert availability_for(QbWorth.ROUND1) == frozenset()
    assert availability_for(QbWorth.FULL) == frozenset({"QB"})
    with pytest.raises(ValueError, match="share of sack rate"):
        candidate1_rates(1.0)


def test_missing_sack_yards_fail_fast() -> None:
    frame = player_seasons_frame([_qb("a", 2024, "LAC", stats={"attempts": 400.0, "sacks_suffered": 30.0})])
    with pytest.raises(ValueError, match="sack_yards_lost"):
        require_sack_yards(frame)


def test_games_share_reads_the_club_and_the_season_in_progress() -> None:
    rows = [_qb("starter", 2026, "LAC", games=6), *_filler(2026, "LAC", 13)]
    rows += [_qb("vet", 2025, "LAC", games=17), *_filler(2025, "LAC", 17)]
    values = onfield_values(player_seasons_frame(rows)).set_index(["player_id", "season"])
    share, progress = values["games_share"].to_dict(), values["in_progress"].to_dict()
    assert share["starter", 2026] == pytest.approx(6 / 13)
    assert progress["starter", 2026]
    assert not progress["vet", 2025]


def test_partial_season_shrinks_toward_the_season_before() -> None:
    assert shrink_partial(0.2, 11.0, 1.2) == pytest.approx((11 * 0.2 + _PARTIAL * 1.2) / (11 + _PARTIAL))
    partial = History((0.3, 1.0, 0.0), (0.5, 1.0, 0.0), 6.0, latest_in_progress=True)
    assert partial.per_game()[0] == pytest.approx((6 * 0.6 + _PARTIAL * 1.0) / (6 + _PARTIAL))
    rookie = History((0.3, 0.0, 0.0), (0.5, 0.0, 0.0), 6.0, latest_in_progress=True)
    assert rookie.per_game()[0] == pytest.approx(0.6)  # no season before: not shrunk


def test_availability_fit_projects_from_per_game_value() -> None:
    rng = np.random.default_rng(3)
    records = []
    for player in range(200):
        talent = rng.uniform(0.4, 1.2)
        for season in range(2012, 2026):
            share = float(rng.choice([1.0, 0.5]))
            records.append({"player_id": f"q{player}", "season": season, "pos": "QB", "age": 26.0,
                            "V": talent * share, "games": 17 * share, "games_share": share,
                            "in_progress": False, "qualifies": True})  # fmt: skip
    fits = fit_positions(pairs(pd.DataFrame(records), range(2014, 2026)), frozenset({"QB"}))
    fit = fits["QB"]
    assert fit.features == AVAILABILITY_FEATURES
    hurt = History((0.5, 1.0, 1.0), (0.5, 1.0, 1.0), 8.5, latest_in_progress=False)
    poor = History((0.5, 0.5, 0.5), (1.0, 1.0, 1.0), 17.0, latest_in_progress=False)
    assert project_forward(fit, hurt, 26.0, 1)[0] > project_forward(fit, poor, 26.0, 1)[0]
    assert 0 < fit.mean_games_share < 1


def _column(model: QbWorth, model_errors: list[float], base: float) -> Column:
    folds = tuple(FoldErrors(2015 + i, np.array([e]), np.array([base])) for i, e in enumerate(model_errors))
    return Column(model, folds)


def test_judge_needs_rmse_folds_and_for_candidate1_its_own_skill() -> None:
    current = _column(QbWorth.ROUND1, [0.5] * 11, 0.6)
    assert judge(current, _column(QbWorth.AVAILABILITY, [0.4] * 6 + [0.5] * 5, 0.6))["passed"]
    assert not judge(current, _column(QbWorth.AVAILABILITY, [0.4] * 5 + [0.51] * 6, 0.6))["passed"]
    quieter = _column(QbWorth.FULL, [0.45] * 11, 0.5)  # lower RMSE, worse ratio to its own baseline
    verdict = judge(current, quieter)
    assert verdict["lower_pooled_rmse"]
    assert verdict["folds_won"] == len(current.folds)
    assert verdict["lower_ratio_to_own_baseline"] is False
    assert not verdict["passed"]


def test_gate_record_carries_qb_worth() -> None:
    record = GateRecord(frozenset(), 1.0, {}, qb_worth=2)
    assert GateRecord.from_payload(record.payload()).qb_worth == int(QbWorth.AVAILABILITY)
    old = {k: v for k, v in record.payload().items() if k != "qb_worth"}
    assert GateRecord.from_payload(old).qb_worth == int(QbWorth.ROUND1)
