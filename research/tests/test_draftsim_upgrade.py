"""Lanes 329 and 331: trade value is the upgrade over the starters (frame.py's rule and upgrade.py's pieces), an
upgrade point priced at 1, a sent player's draft-year cap saved at the free-agency share.

The hand cases here are mirrored in api/internal/nfldraft/upgrade_test.go, so the engine and the reference
agree on the same numbers: a club holding quarterbacks of 30 and 5, season weights 1 and 0.5, the free-agency
share 0.5."""

from collections.abc import Mapping

import pytest

from research.draftsim.value.frame import Club, Frame, PickAsset, PlayerAsset, frame_gain, upgrade
from research.draftsim.value.upgrade import median_club

WEIGHTS = (1.0, 0.5)
SHARE = 0.5


def _qb(pid: str, worth: float, cap: float, bonus: float = 0.0, **resign: object) -> PlayerAsset:
    return PlayerAsset(pid, "QB", (worth, worth), (cap, cap), (bonus, 0.0), (True, True), **resign)  # type: ignore[arg-type]


def _frame(holdings: Mapping[str, tuple[float, ...]]) -> Frame:
    return Frame(WEIGHTS, {"QB": 1.6}, club=Club({"QB": holdings}, SHARE))


CLUB: dict[str, tuple[float, ...]] = {"a": (30.0, 30.0), "b": (5.0, 5.0)}
INCOMING = _qb("x", 40.0, 50e6, 10e6)
STARTER = _qb("a", 30.0, 20e6)


def test_upgrade_is_the_starters_total_with_him_less_without() -> None:
    assert upgrade(CLUB, "QB", "x", (40.0, 20.0)) == [10.0, 0.0]
    assert upgrade(CLUB, "QB", "a", (30.0, 30.0)) == [25.0, 25.0]  # he is held: read without him


def test_receiving_pays_cap_less_bonus_and_need_does_not_multiply() -> None:
    # on-field 10 + 0.5 x 10 = 15, cost 1 x 40 + 0.5 x 50 = 65: the receiving side has no asymmetry.
    assert frame_gain(_frame(CLUB), [INCOMING], []) == pytest.approx(-50.0)


def test_holding_saves_draft_year_cap_at_the_share_and_loses_the_upgrade() -> None:
    # on-field -(25 + 12.5) = -37.5, cap saved 0.5 x 20 (this season, at the share) + 0.5 x 20 (next, in full).
    assert frame_gain(_frame(CLUB), [], [STARTER]) == pytest.approx(-17.5)


def test_without_a_share_the_holding_side_saves_its_cap_in_full() -> None:
    full = Frame(WEIGHTS, {}, club=Club({"QB": CLUB}))
    assert frame_gain(full, [], [STARTER]) == pytest.approx(-37.5 + 20.0 + 10.0)


def test_a_trade_at_one_position_counts_jointly() -> None:
    # Starters 30 then 40: +10 + 5 = 15, costs -65 + 20: -30.
    assert frame_gain(_frame(CLUB), [INCOMING], [STARTER]) == pytest.approx(-30.0)


def test_a_club_that_does_not_hold_him_loses_his_upgrade_over_it() -> None:
    neutral = Frame(WEIGHTS, {}, club=Club({"QB": {"m": (20.0, 20.0)}}, SHARE))
    # -(20 + 10) on the field, his cap 0.5 x 50 + 0.5 x 50 saved, his 10 of bonus dead.
    assert frame_gain(neutral, [], [INCOMING]) == pytest.approx(-30.0 + 50.0 - 10.0)


def test_resign_value_follows_the_upgrade() -> None:
    player = _qb("r", 40.0, 0.0, resign_probability=0.5, resign_apy=5e6, resign_seasons=(1,))
    # On the field 10 + 5 = 15 at no cost, then season 1's rights: 0.5 x 0.5 x max(0, 10 - 5) = 1.25.
    assert frame_gain(_frame(CLUB), [player], []) == pytest.approx(16.25)


def test_picks_are_unchanged() -> None:
    pick = PickAsset("p", (4.0, 2.0))
    assert frame_gain(_frame(CLUB), [pick], []) == pytest.approx(5.0)


def test_without_a_club_the_frame_is_the_reference_as_before() -> None:
    legacy = Frame(WEIGHTS, {"QB": 1.5})
    # 1.5 x ((40 - 40) + 0.5 x (40 - 50)) = -7.5.
    assert frame_gain(legacy, [INCOMING], []) == pytest.approx(-7.5)


def test_median_club_takes_each_slot_s_median() -> None:
    clubs: dict[str, dict[str, dict[str, tuple[float, ...]]]] = {
        "A": {"QB": {"1": (30.0,)}},
        "B": {"QB": {"2": (10.0,)}},
        "C": {"QB": {}},
    }
    assert median_club(clubs, 1)["QB"] == {"median:QB:1": (10.0,)}
    two: dict[str, dict[str, dict[str, tuple[float, ...]]]] = {
        "A": {"WR": {"1": (9.0,), "2": (3.0,)}},
        "B": {"WR": {"3": (5.0,)}},
    }
    wide = median_club(two, 1)["WR"]
    assert wide == {"median:WR:1": (7.0,), "median:WR:2": (1.5,), "median:WR:3": (0.0,)}
