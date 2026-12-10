"""Lane 329: trade value is the upgrade over the starters (frame.py's rule and upgrade.py's pieces).

The hand cases here are mirrored in api/internal/nfldraft/upgrade_test.go, so the engine and the reference
agree on the same numbers."""

import math

import pandas as pd
import pytest

from research.draftsim.value.frame import Club, Frame, PickAsset, PlayerAsset, frame_gain, upgrade
from research.draftsim.value.upgrade import median_club, shrink, starter_levels

WEIGHTS = (1.0, 0.5)
RATES = {"QB": 2.0}


def _qb(pid: str, worth: float, cap: float, bonus: float = 0.0, **resign: object) -> PlayerAsset:
    return PlayerAsset(pid, "QB", (worth, worth), (cap, cap), (bonus, 0.0), (True, True), **resign)  # type: ignore[arg-type]


def _frame(holdings: dict[str, tuple[float, ...]]) -> Frame:
    return Frame(WEIGHTS, {"QB": 1.6}, club=Club({"QB": holdings}, RATES))


CLUB = {"a": (30.0, 30.0), "b": (5.0, 5.0)}
INCOMING = _qb("x", 40.0, 50e6, 10e6)
STARTER = _qb("a", 30.0, 20e6)


def test_upgrade_is_the_starters_total_with_him_less_without() -> None:
    assert upgrade(CLUB, "QB", "x", (40.0, 20.0)) == [10.0, 0.0]
    assert upgrade(CLUB, "QB", "a", (30.0, 30.0)) == [25.0, 25.0]  # he is held: read without him


def test_receiving_pays_cap_less_bonus_and_need_does_not_multiply() -> None:
    # on-field 2 x (10 + 0.5 x 10) = 30, cost 1 x 40 + 0.5 x 50 = 65.
    assert frame_gain(_frame(CLUB), [INCOMING], []) == pytest.approx(-35.0)


def test_holding_saves_cap_and_loses_the_upgrade() -> None:
    # on-field -2 x (25 + 12.5) = -75, cap saved 20 + 10 = 30.
    assert frame_gain(_frame(CLUB), [], [STARTER]) == pytest.approx(-45.0)


def test_a_trade_at_one_position_counts_jointly() -> None:
    # Starters 30 then 40: +2 x (10 + 5) = 30, costs -65 + 30: -5, not -35 - 45.
    assert frame_gain(_frame(CLUB), [INCOMING], [STARTER]) == pytest.approx(-5.0)


def test_a_club_that_does_not_hold_him_loses_his_upgrade_over_it() -> None:
    neutral = Frame(WEIGHTS, {}, club=Club({"QB": {"m": (20.0, 20.0)}}, RATES))
    # Sending a player the median club does not hold: 2 x -(20 + 10) on the field, his cap 75 saved, his 10 of bonus dead.
    assert frame_gain(neutral, [], [INCOMING]) == pytest.approx(-60.0 + 75.0 - 10.0)


def test_resign_value_follows_the_upgrade() -> None:
    player = _qb("r", 40.0, 0.0, resign_probability=0.5, resign_apy=15e6, resign_seasons=(1,))
    # On the field 2 x (10 + 5) = 30 at no cost, then season 1's rights: 0.5 x 0.5 x max(0, 2 x 10 - 15) = 1.25.
    assert frame_gain(_frame(CLUB), [player], []) == pytest.approx(31.25)


def test_picks_are_unchanged() -> None:
    pick = PickAsset("p", (4.0, 2.0))
    assert frame_gain(_frame(CLUB), [pick], []) == pytest.approx(5.0)


def test_without_a_club_the_frame_is_the_reference_as_before() -> None:
    legacy = Frame(WEIGHTS, {"QB": 1.5})
    # 1.5 x ((40 - 40) + 0.5 x (40 - 50)) = -7.5.
    assert frame_gain(legacy, [INCOMING], []) == pytest.approx(-7.5)


def test_median_club_takes_each_slot_s_median() -> None:
    clubs = {"A": {"QB": {"1": (30.0,)}}, "B": {"QB": {"2": (10.0,)}}, "C": {"QB": {}}}
    assert median_club(clubs, 1)["QB"] == {"median:QB:1": (10.0,)}
    wide = median_club({"A": {"WR": {"1": (9.0,), "2": (3.0,)}}, "B": {"WR": {"3": (5.0,)}}}, 1)["WR"]
    assert wide == {"median:WR:1": (7.0,), "median:WR:2": (1.5,), "median:WR:3": (0.0,)}


def test_shrink_goes_halfway_in_logs_at_twenty_hits() -> None:
    assert shrink(4.0, 20) == pytest.approx(2.0)
    assert shrink(4.0, 0) == 1.0
    assert shrink(1000.0, 1_000_000) == pytest.approx(10.0, rel=1e-3)
    assert math.isclose(shrink(0.25, 20), 0.5)


def test_starter_levels_read_each_club_seasons_k_best() -> None:
    values = pd.DataFrame(
        [
            {"season": 2020, "team": "A", "pos": "QB", "V": 1.0},
            {"season": 2020, "team": "A", "pos": "QB", "V": 0.2},
            {"season": 2020, "team": "B", "pos": "QB", "V": 0.6},
            {"season": 2020, "team": "C", "pos": "QB", "V": 0.4},
        ]
    )
    assert starter_levels(values)["QB"] == pytest.approx(0.6)
