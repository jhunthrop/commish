"""Lanes 329, 332 and 333: trade value is the upgrade over the starters on premium-scaled trade worth (frame.py's
rule and upgrade.py's pieces), a sent player's draft-year cap saved at the free-agency share, the premium only in a
veteran season, a rebuild club's seller rule on the veterans it sends.

The hand cases here are mirrored in api/internal/nfldraft/upgrade_test.go, so the engine and the reference
agree on the same numbers. The club holds veteran quarterbacks of 30 and 5 at p[QB] = 2, so its premium-scaled
holdings are 60 and 10."""

from collections.abc import Mapping
from dataclasses import replace

import pytest

from research.draftsim.value.frame import Club, Frame, PickAsset, PlayerAsset, asset_value, frame_gain, upgrade
from research.draftsim.value.going import going_rate, neutral_gain
from research.draftsim.value.trade_terms import SellerRule
from research.draftsim.value.upgrade import median_club
from research.draftsim.value.upgrade_gate import before_trade

WEIGHTS = (1.0, 0.5)
RATES = {"QB": 2.0}  # p[QB]


def _qb(pid: str, worth: float, cap: float, bonus: float = 0.0, **extra: object) -> PlayerAsset:
    """A veteran quarterback: his trade worth is his worth unless named."""
    kwargs = {"trade_worth_by_season": (worth, worth), **extra}
    return PlayerAsset(pid, "QB", (worth, worth), (cap, cap), (bonus, 0.0), (True, True), **kwargs)  # type: ignore[arg-type]


def _frame(holdings: Mapping[str, tuple[float, ...]], seller: SellerRule | None = None) -> Frame:
    return Frame(WEIGHTS, {"QB": 1.6}, club=Club({"QB": holdings}, RATES, seller=seller))


CLUB = {"a": (60.0, 60.0), "b": (10.0, 10.0)}
INCOMING = _qb("x", 40.0, 50e6, 10e6)
STARTER = _qb("a", 30.0, 20e6, age=31.0)
SELLER = SellerRule(0.5, 30.0)


def test_upgrade_is_the_starters_total_with_him_less_without() -> None:
    assert upgrade(CLUB, "QB", "x", (80.0, 40.0)) == [20.0, 0.0]
    assert upgrade(CLUB, "QB", "a", (60.0, 60.0)) == [50.0, 50.0]  # he is held: read without him


def test_receiving_pays_cap_less_bonus_and_need_does_not_multiply() -> None:
    # on-field (80 - 60) + 0.5 x 20 = 30, cost 1 x 40 + 0.5 x 50 = 65.
    assert frame_gain(_frame(CLUB), [INCOMING], []) == pytest.approx(-35.0)


def test_holding_saves_cap_and_loses_the_upgrade() -> None:
    # on-field -(50 + 25) = -75, cap saved 20 + 10 = 30.
    assert frame_gain(_frame(CLUB), [], [STARTER]) == pytest.approx(-45.0)


def test_a_trade_at_one_position_counts_jointly() -> None:
    # Starters 60 then 80: +(20 + 10) = 30, costs -65 + 30: -5, not -35 - 45.
    assert frame_gain(_frame(CLUB), [INCOMING], [STARTER]) == pytest.approx(-5.0)


def test_a_club_that_does_not_hold_him_loses_his_upgrade_over_it() -> None:
    neutral = Frame(WEIGHTS, {}, club=Club({"QB": {"m": (40.0, 40.0)}}, RATES))
    # Sending a player the median club does not hold: -(40 + 20) on the field, his cap 75 saved, his 10 of bonus dead.
    assert frame_gain(neutral, [], [INCOMING]) == pytest.approx(-60.0 + 75.0 - 10.0)


def test_resign_value_follows_the_upgrade() -> None:
    player = _qb("r", 40.0, 0.0, resign_probability=0.5, resign_apy=15e6, resign_seasons=(1,))
    # On the field 20 + 10 = 30 at no cost, then season 1's rights: 0.5 x 0.5 x max(0, 20 - 15) = 1.25.
    assert frame_gain(_frame(CLUB), [player], []) == pytest.approx(31.25)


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
    wide = median_club({"A": {"WR": {"1": (9.0,), "2": (3.0,)}}, "B": {"WR": {"3": (5.0,)}}}, 1)["WR"]
    assert wide == {"median:WR:1": (7.0,), "median:WR:2": (1.5,), "median:WR:3": (0.0,)}


def test_holding_saves_the_draft_year_cap_at_the_free_agency_share() -> None:
    frame = Frame(WEIGHTS, {}, club=Club({"QB": CLUB}, RATES, free_agency_share=0.1))
    # on-field -(50 + 25) = -75, cap saved 0.1 x 20 + 0.5 x 20 = 12.
    assert frame_gain(frame, [], [STARTER]) == pytest.approx(-63.0)


def test_receiving_is_unchanged_by_the_free_agency_share() -> None:
    frame = Frame(WEIGHTS, {}, club=Club({"QB": CLUB}, RATES, free_agency_share=0.1))
    assert frame_gain(frame, [INCOMING], []) == pytest.approx(-35.0)


def test_the_rule_reads_trade_worth_and_the_reference_model_worth() -> None:
    veteran = _qb("v", 40.0, 50e6, 10e6, trade_worth_by_season=(60.0, 60.0))
    # Rule: (120 - 60) + 0.5 x 60 = 90 on the field, cost 65.
    assert frame_gain(_frame(CLUB), [veteran], []) == pytest.approx(25.0)
    # Reference: 1.5 x ((40 - 40) + 0.5 x (40 - 50)), model worth as before.
    assert frame_gain(Frame(WEIGHTS, {"QB": 1.5}), [veteran], []) == pytest.approx(-7.5)


def test_the_premium_applies_in_veteran_seasons_only() -> None:
    # Season 0 is his option season (a rookie season): 40 against 60 adds nothing; season 1 at 80: 0.5 x 20 = 10.
    optioned = _qb("o", 40.0, 50e6, 10e6, veteran_by_season=(False, True))
    assert frame_gain(_frame(CLUB), [optioned], []) == pytest.approx(10.0 - 65.0)
    # A rookie deal (no trade worth) reads at 1 in every season: 40 never beats 60.
    rookie = replace(INCOMING, trade_worth_by_season=None)
    assert frame_gain(_frame(CLUB), [rookie], []) == pytest.approx(-65.0)


def test_a_rebuild_club_discounts_an_old_veteran_it_sends_past_the_first_season() -> None:
    # He reads 60 then 0.5 x 60 = 30: on-field -(50 + 0.5 x 20) = -60, cap saved 30.
    assert frame_gain(_frame(CLUB, SELLER), [], [STARTER]) == pytest.approx(-30.0)
    # Younger than the rule's age: unchanged.
    young = replace(STARTER, age=29.0)
    assert frame_gain(_frame(CLUB, SELLER), [], [young]) == pytest.approx(-45.0)
    # Receiving is unchanged by the rule.
    assert frame_gain(_frame(CLUB, SELLER), [replace(INCOMING, age=33.0)], []) == pytest.approx(-35.0)


def test_a_gate_reads_the_receiver_s_club_before_the_trade() -> None:
    """Lane 333 amendment A2: a pack as of the trade date can already list him on the receiver's books."""
    booked = _frame({**CLUB, "x": (80.0, 80.0)})
    assert frame_gain(booked, [INCOMING], []) == pytest.approx(-65.0)  # read against himself, he adds nothing
    assert frame_gain(before_trade(booked, [INCOMING]), [INCOMING], []) == pytest.approx(-35.0)


def test_the_going_rate_is_the_mean_over_the_five_clubs_he_is_worth_most_to() -> None:
    """Amendment A3, mirrored in upgrade_test.go: he reads 80 a season and costs 65, so 55 at an empty club, 40 over a
    starter of 10, -35 over 60, -50 over 70, -65 over 90; his own club is excluded."""
    held: dict[str, dict[str, tuple[float, ...]]] = {
        "OWN": {}, "E": {}, "H": {}, "B": {"b": (10.0, 10.0)}, "A": {"a": (60.0, 60.0)},
        "F": {"f": (70.0, 70.0)}, "G": {"g": (90.0, 90.0)},
    }  # fmt: skip
    clubs = {team: Club({"QB": h}, RATES) for team, h in held.items()}
    assert going_rate(clubs, WEIGHTS, INCOMING, "OWN") == pytest.approx((55 + 55 + 40 - 35 - 50) / 5)
    few = {team: clubs[team] for team in ("OWN", "A", "B")}
    assert going_rate(few, WEIGHTS, INCOMING, "OWN") == pytest.approx((40 - 35) / 2)


def test_a_rebuild_club_holds_an_old_veteran_at_the_going_rate_floor() -> None:
    """Amendment A3: the rule reads him at 30; a going rate of 50 lifts him to 40 at a floor of 0.8, not at 0.5."""
    for floor, want in ((0.8, 40.0), (0.5, 30.0)):
        frame = _frame(CLUB, replace(SELLER, going_rate_floor=floor))
        assert frame.club is not None
        frame = replace(frame, club=replace(frame.club, going_rates={"a": 50.0}))
        assert asset_value(frame, STARTER, receiving=False) == pytest.approx(want)
        assert frame_gain(frame, [], [STARTER]) == pytest.approx(-want)
    assert frame_gain(frame, [], [replace(STARTER, age=29.0)]) == pytest.approx(-45.0)


def test_the_neutral_gain_reads_going_rates_and_dead_money() -> None:
    neutral = Frame(WEIGHTS, {}, club=Club({"QB": {"m": (40.0, 40.0)}}, RATES))
    pick = PickAsset("p", (10.0, 4.0))
    # In: the pick, 10 + 0.5 x 4 = 12; out: his going rate 20 and his 10 of bonus dead.
    assert neutral_gain(neutral, {"x": 20.0}, [pick], [INCOMING]) == pytest.approx(12 - 20 - 10)
