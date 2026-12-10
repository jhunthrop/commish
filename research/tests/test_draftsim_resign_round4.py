"""Re-sign round 4 (Lane 326, round 4 preregistration): the rookie-deal reads, the option status, the option-window
events, the round 4 trees, the rookie-deal subgroup, the gate's date guard and the round in the gates record."""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, cast

import numpy as np
import pandas as pd
import pytest

from research.draftsim.value.load import ContractLine, ContractView
from research.draftsim.value.resign import FEATURE_SETS, ROUND3, ROUND4, fit_calibrated_trees
from research.draftsim.value.resign_events import (
    OPTION_LEVELS,
    UNDRAFTED_ROUND,
    Round4Events,
    draft_rounds,
    labeled_events,
    option_status,
    rookie_window,
    window_season,
)
from research.draftsim.value.resign_reads import SeasonReads, starters_median
from research.draftsim.value.resign_round4 import (
    INTERIM_STATUS,
    LABELS_COMPLETE,
    MIN_QUARTILE_GAP,
    confirmed_record,
    interim_checks,
    judge_round4,
    rookie_subgroup,
    run_resign_gate_round4,
)
from research.draftsim.value.results import RESIGN_INTERIM_PIECE, GateRecord

_CAPS = dict.fromkeys(range(2010, 2032), 200_000_000.0)
_STARTER_WORTH = 0.6


def _deal(  # noqa: PLR0913 - a contract's fields, each test names the few it needs
    cid: str,
    signed: int,
    seasons: Sequence[int],
    *,
    player: str = "00-1",
    kind: str = "Drafted",
    overall: int | None = 10,
    status: str = "Expired",
    team: str = "DET",
    years: int | None = None,
) -> ContractView:
    lines = {s: ContractLine(s, team, 1.0, 1.0, 0.0, 0.0, False) for s in seasons}
    return ContractView(cid, player, 1, "Player", "QB", team, signed, years or len(seasons), 5_000_000.0, signed, False,
                        lines, kind, status, overall)  # fmt: skip


def _row(player: str, season: int, v: float, team: str = "DET") -> dict[str, object]:
    return {"player_id": player, "season": season, "team": team, "pos": "QB", "position": "QB", "V": v,
            "share": 0.9, "age": 25.0, "games": 17, "offense_snaps": 900, "defense_snaps": 0, "st_snaps": 0,
            "team_offense_snaps": 1000, "team_defense_snaps": 1000, "team_st_snaps": 400}  # fmt: skip


def test_option_status_has_four_levels_and_reads_what_is_known() -> None:
    assert OPTION_LEVELS == ("not_eligible", "exercised", "undecided", "declined")
    assert option_status(_deal("a", 2020, range(2020, 2024), overall=40), 2023, 2023) == "not_eligible"
    assert option_status(_deal("a", 2020, range(2020, 2024), kind="UFA"), 2023, 2023) == "not_eligible"
    assert option_status(_deal("a", 2020, range(2020, 2025)), 2024, 2024) == "exercised"
    assert option_status(_deal("a", 2020, range(2020, 2024)), 2023, 2023) == "declined"
    extended_in_year_four = _deal("a", 2020, range(2020, 2024), status="Extended")
    assert option_status(extended_in_year_four, 2023, 2023) == "exercised"  # the call in section 3.4
    # A 2024 first-rounder in a pack built after the 2026 season: decided in the spring of 2027.
    assert option_status(_deal("a", 2024, range(2024, 2028), status="Active"), 2027, 2026) == "undecided"
    assert option_status(_deal("a", 2023, range(2023, 2027), status="Active"), 2026, 2026) == "declined"
    # An extension after the third season ends the deal before the decision.
    assert option_status(_deal("a", 2020, range(2020, 2023), status="Extended"), 2022, 2022) == "undecided"


def _league() -> pd.DataFrame:
    return pd.DataFrame([_row(p, s, v) for p, v in (("00-1", 0.9), ("00-2", 0.2)) for s in range(2020, 2025)])


def test_option_window_events_read_undecided_and_label_whether_he_is_held() -> None:
    exercised = _deal("a", 2020, range(2020, 2025))
    declined = _deal("b", 2020, range(2020, 2024), player="00-2")
    rounds = draft_rounds(pd.DataFrame({"player_id": ["00-1", "00-2", None], "round": [1, 1, 3]}))
    plain = labeled_events([exercised, declined], _league(), _CAPS, range(2013, 2026))
    assert set(plain["window"]) == {0.0}
    events = labeled_events([exercised, declined], _league(), _CAPS, range(2013, 2026), round4=Round4Events(rounds))
    keyed = events.set_index(events["player_id"] + events["window"].map({0.0: ":deal", 1.0: ":window"}))
    window = keyed.loc["00-1:window"]
    assert (window["season"], window["option_status"], window["resigned"]) == (2023, "undecided", 1)
    assert np.isnan(window["next_apy_share"])
    assert keyed.loc["00-1:deal", "option_status"] == "exercised"
    assert keyed.loc["00-2:window", "resigned"] == 0
    assert keyed.loc["00-2:deal", "option_status"] == "declined"
    ordinary = keyed.loc["00-1:deal"]
    assert (ordinary["rookie_deal"], ordinary["draft_round"], ordinary["seasons_since_draft"]) == (1.0, 1, 4)


def test_an_option_window_event_is_held_by_a_new_deal_too() -> None:
    declined = _deal("b", 2020, range(2020, 2024), player="00-2")
    resigned = _deal("c", 2024, range(2024, 2026), player="00-2", kind="UFA", overall=10, status="Active")
    events = labeled_events([declined, resigned], _league(), _CAPS, range(2013, 2026), round4=Round4Events({}))
    assert events.loc[events["window"] == 1, "resigned"].tolist() == [1]
    assert events.loc[events["window"] == 0, "draft_round"].tolist() == [UNDRAFTED_ROUND]  # the picks do not name him


def test_every_rookie_deal_has_a_window_event_even_when_extended_before_its_last_season() -> None:
    """Amendment A1: a second-rounder extended after his third season, and one who reached his last season."""
    extended = _deal("a", 2020, range(2020, 2023), overall=50, status="Extended", years=4)
    extension = _deal("b", 2023, range(2023, 2027), overall=50, kind="Extension", status="Active")
    walked = _deal("c", 2020, range(2020, 2024), player="00-2", overall=50)
    assert window_season(extended) == window_season(walked) == 2023  # noqa: PLR2004
    events = labeled_events([extended, extension, walked], _league(), _CAPS, range(2013, 2026), round4=Round4Events({}))
    window = events[events["window"] == 1].set_index("player_id")
    assert (window.loc["00-1", "season"], window.loc["00-1", "resigned"]) == (2023, 1)
    assert (window.loc["00-2", "resigned"], window.loc["00-2", "rookie_window"]) == (0, 1.0)
    assert window.loc["00-1", "option_status"] == "not_eligible"
    last_season = events[(events["window"] == 0) & (events["player_id"] == "00-2")].iloc[0]
    assert last_season["rookie_window"] == 0.0
    # In a pack built after the 2026 season, a 2024 second-rounder's deal (last season 2027) is read early.
    assert rookie_window(_deal("d", 2024, range(2024, 2028), overall=50, status="Active"), 2026)
    assert not rookie_window(_deal("e", 2023, range(2023, 2027), status="Active"), 2026)  # option decided
    assert not rookie_window(_deal("f", 2024, range(2024, 2028), kind="UFA", status="Active"), 2026)


def test_worth_reads_against_the_median_of_the_league_starters() -> None:
    assert starters_median(np.arange(1.0, 41.0), "QB") == pytest.approx(np.median(np.arange(9.0, 41.0)))
    reads = SeasonReads.of(_league())
    assert reads.read("00-1", "QB", 2022).worth_rel == pytest.approx(0.9 / 0.55)
    assert reads.read("00-9", "QB", 2022).worth_rel == 0.0


def _synthetic(n: int, seed: int) -> pd.DataFrame:
    """Rookie-deal events whose chance climbs steeply with worth."""
    rng = np.random.default_rng(seed)
    v = rng.uniform(0, 1.2, n)
    rookie = rng.integers(0, 2, n).astype(float)
    logit = -3.0 + 5.0 * v
    resigned = (rng.uniform(0, 1, n) < 1 / (1 + np.exp(-logit))).astype(int)
    return pd.DataFrame({
        "position": "WR", "group": "WR", "kind": np.where(rookie > 0, "r2", "veteran"), "age": rng.uniform(22, 30, n),
        "v": v, "apy_share": 0.01, "space_share": 0.1, "tenure": 4, "share": v * 0.8, "share_prev": v * 0.7,
        "share_max": v * 0.8, "starter": (v > _STARTER_WORTH).astype(float), "guarantee_share": 0.01, "first_round": 0.0,
        "option": 0.0, "rank": (1.3 - v) * 1.5, "rookie_deal": rookie, "draft_round": 2, "seasons_since_draft": 4,
        "worth_rel": v / _STARTER_WORTH, "option_status": rng.choice(list(OPTION_LEVELS), n), "window": 0.0, "rookie_window": rookie,
        "resigned": resigned, "season": 2013 + rng.integers(0, 13, n), "next_apy_share": np.nan,
    })  # fmt: skip


def test_round4_trees_read_the_option_one_hot_and_worth_over_the_median() -> None:
    rows = _synthetic(3000, 1)
    assert ROUND4.design(rows).shape[1] == ROUND3.design(rows).shape[1] + 5 + len(OPTION_LEVELS) - 1
    assert "option" not in ROUND4.numeric and "worth_rel" in ROUND4.numeric
    assert ROUND4.monotone["worth_rel"] == 1
    assert FEATURE_SETS[3] is ROUND3 and FEATURE_SETS[4] is ROUND4
    model = fit_calibrated_trees(rows, ROUND4)
    assert model.payload()["trees"]["round"] == 4  # noqa: PLR2004
    low, high = rows.iloc[[0]].assign(v=0.05, worth_rel=0.1), rows.iloc[[0]].assign(v=1.1, worth_rel=1.8)
    assert model.predict(high)[0] > model.predict(low)[0]


def test_the_rookie_subgroup_reads_worth_against_the_chance() -> None:
    frame = pd.DataFrame({"v": np.arange(8.0), "rookie_deal": [1.0] * 8})
    rising = rookie_subgroup(np.linspace(0.1, 0.8, 8), frame)
    assert rising["passed"] and rising["spearman"] == pytest.approx(1.0)
    assert rising["quartile_gap"] == pytest.approx(0.6)
    flat = rookie_subgroup(np.full(8, 0.3), frame.assign(rookie_deal=[1.0] * 7 + [0.0]))
    assert not flat["passed"] and flat["events"] == 7  # noqa: PLR2004
    assert flat["quartile_gap"] < MIN_QUARTILE_GAP


def test_judge_round4_needs_the_gate_and_the_subgroup_and_bootstraps_a_small_holdout() -> None:
    rows = _synthetic(3000, 2)
    train, holdout = rows[rows["season"] < 2025], rows[rows["season"] == 2025]  # noqa: PLR2004
    judged = judge_round4(train, holdout.head(120))
    assert judged["passed"] == (judged["gate"]["passed"] and judged["subgroup"]["passed"])
    low, high = judged["bootstrap_90"]["skill"]
    assert low <= judged["gate"]["skill"] <= high


def test_the_gate_refuses_before_the_fresh_holdout_is_labeled() -> None:
    with pytest.raises(ValueError, match="not labeled until 2027-03-25"):
        run_resign_gate_round4(cast("Any", None), datetime(2027, 3, 24, tzinfo=UTC))
    assert datetime(2027, 3, 25, tzinfo=UTC) == LABELS_COMPLETE  # amendment A2.2


def test_an_outcome_is_known_when_held_signed_elsewhere_or_retired() -> None:
    """Amendment A2.2: a pending free agent with no deal anywhere is unknown and leaves the confirmatory holdout."""
    walked = _deal("a", 2022, range(2022, 2026), overall=50)
    elsewhere = _deal("b", 2026, range(2026, 2028), kind="UFA", overall=50, status="Active", team="BUF")
    pending = _deal("c", 2022, range(2022, 2026), player="00-2", overall=50)
    retired = _deal("d", 2022, range(2022, 2026), player="00-3", overall=50, status="Retired")
    league = pd.DataFrame([_row(p, s, 0.5) for p in ("00-1", "00-2", "00-3") for s in range(2022, 2026)])
    events = labeled_events([walked, elsewhere, pending, retired], league, _CAPS, [2025], round4=Round4Events({}))
    ordinary = events[events["window"] == 0].set_index("player_id")
    assert ordinary["outcome_known"].to_dict() == {"00-1": True, "00-2": False, "00-3": True}
    assert ordinary["resigned"].to_dict() == {"00-1": 0, "00-2": 0, "00-3": 0}


def test_the_gates_record_carries_the_round() -> None:
    record = GateRecord(frozenset(), 0.0, {})
    assert record.resign_round == 3  # noqa: PLR2004
    assert GateRecord.from_payload({**record.payload(), "resign_round": 4}).resign_round == 4  # noqa: PLR2004
    older = {k: v for k, v in record.payload().items() if k != "resign_round"}
    assert GateRecord.from_payload(older).resign_round == 3  # noqa: PLR2004
    rates = record.with_resign(passed=False)
    interim = rates.with_resign_round(4, INTERIM_STATUS, interim=True)
    assert (interim.resign_model, interim.resign_round, interim.resign_status) == (True, 4, "interim, fourth look")
    assert [f.piece for f in interim.fallbacks] == [RESIGN_INTERIM_PIECE]  # the past-rates piece drops
    assert "odds" not in interim.fallbacks[0].label
    assert GateRecord.from_payload(interim.payload()) == interim
    confirmed = confirmed_record(interim, passed=True)
    assert (confirmed.resign_round, confirmed.resign_status, confirmed.fallbacks) == (4, "confirmed", ())
    failed = confirmed_record(interim, passed=False)
    assert (failed.resign_model, failed.resign_round, failed.fallbacks) == (True, 3, ())
    assert failed.resign_status == "round 4 failed its confirmatory gate"


def _described(round4_skill: float, slope: float, *, subgroup: bool = True) -> dict[str, Any]:
    def judged(skill: float, slope: float) -> dict[str, Any]:
        return {"gate": {"skill": skill, "slope": slope}, "subgroup": {"passed": subgroup}}

    return {"round4_ordinary_events": judged(round4_skill, slope), "round3_ordinary_events": judged(0.131, 1.129),
            "round4_all_events": judged(0.207, 1.031)}  # fmt: skip


def test_the_interim_needs_the_skill_margin_the_slope_band_and_the_subgroup() -> None:
    """Amendment A2.1, on the fourth look's numbers (0.160 against 0.131, slope 1.182)."""
    assert interim_checks(_described(0.160, 1.182))["passed"]
    assert not interim_checks(_described(0.145, 1.182))["passed"]  # a gain under 0.02
    assert not interim_checks(_described(0.160, 1.21))["passed"]
    assert not interim_checks(_described(0.160, 1.182, subgroup=False))["passed"]
