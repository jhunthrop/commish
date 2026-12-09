"""Who each team re-signs (Lane 318, re-sign preregistration): events and labels, the features, the model, the
fallback, the gate's measures, the new deal's cost and what the pack counts past an expiry."""

import math
from collections.abc import Sequence

import numpy as np
import pandas as pd
import pytest

from research.draftsim.value.expiring import ResignFits, pending_contracts, read_resigns
from research.draftsim.value.load import ContractLine, ContractView
from research.draftsim.value.resign import (
    apy_mae,
    fit_apy,
    fit_fallback,
    fit_model,
    judge_gate,
)
from research.draftsim.value.resign_events import (
    ClubBooks,
    Expiry,
    contract_end,
    deal_kind,
    held_after,
    labeled_events,
)
from research.draftsim.value.resign_gate import resign_gate
from research.draftsim.value.resign_reads import SeasonRead, SeasonReads
from research.draftsim.value.results import RESIGN_LABEL, RESIGN_PIECE, FallbackPiece, GateRecord

_CAPS = dict.fromkeys(range(2010, 2032), 200000000.0)
_STARTER_V = 0.6


def _contract(  # noqa: PLR0913 - a contract's fields, each test names the few it needs
    cid: str,
    team: str,
    signed: int,
    seasons: Sequence[int],
    *,
    player: str = "00-1",
    kind: str = "UFA",
    status: str = "Expired",
    apy: float = 10_000_000.0,
    overall: int | None = None,
    void: Sequence[int] = (),
    cap_number: float = 10_000_000.0,
) -> ContractView:
    lines = {s: ContractLine(s, team, cap_number, cap_number, 0.0, 0.0, s in void) for s in seasons}
    return ContractView(cid, player, 1, "Player", "WR", team, signed, max(len(seasons), 1), apy, None, False, lines,
                        kind, status, overall)  # fmt: skip


def _values(player: str = "00-1", seasons: Sequence[int] = range(2013, 2026), v: float = 0.8) -> pd.DataFrame:
    return pd.DataFrame([{"player_id": player, "season": s, "V": v, "age": 20.0 + s - 2013, "pos": "WR",
                          "team": "DET", "share": 0.7, "games": 17, "offense_snaps": 700, "defense_snaps": 0,
                          "st_snaps": 0, "team_offense_snaps": 1000, "team_defense_snaps": 1000,
                          "team_st_snaps": 400} for s in seasons])  # fmt: skip


def _events(contracts: Sequence[ContractView], values: pd.DataFrame | None = None) -> pd.DataFrame:
    return labeled_events(contracts, _values() if values is None else values, _CAPS, range(2013, 2026))


def test_the_end_is_the_first_unbroken_run_of_real_seasons() -> None:
    run_ends, no_lines = 2023, 2020
    assert contract_end(_contract("a", "MIN", 2022, [2022, run_ends, 2026, 2027])) == run_ends
    assert contract_end(_contract("a", "MIN", 2022, [2022, run_ends, 2024], void=[2024])) == run_ends
    assert contract_end(_contract("a", "MIN", no_lines, [])) == no_lines


def test_deal_kinds_read_the_round() -> None:
    assert deal_kind(_contract("a", "BUF", 2018, [2018], kind="Drafted", overall=7)) == "r1"
    assert deal_kind(_contract("a", "BUF", 2018, [2018], kind="Drafted", overall=50)) == "r2"
    assert deal_kind(_contract("a", "BUF", 2018, [2018], kind="Drafted", overall=120)) == "r3_4"
    assert deal_kind(_contract("a", "BUF", 2018, [2018], kind="Drafted", overall=200)) == "r5_7"
    assert deal_kind(_contract("a", "BUF", 2018, [2018], kind="UDFA")) == "undrafted"
    assert deal_kind(_contract("a", "BUF", 2018, [2018], kind="UFA")) == "veteran"


def test_an_extension_with_the_club_is_a_resign() -> None:
    rookie = _contract("a", "BUF", 2018, [2018, 2019, 2020], kind="Drafted", status="Extended", overall=7)
    extension = _contract("b", "BUF", 2021, [2021, 2022, 2023, 2024, 2025], kind="Extension", status="Active")
    events = _events([rookie, extension])
    assert len(events) == 1
    row = events.iloc[0]
    assert (row["season"], row["resigned"], row["kind"]) == (2020, 1, "r1")
    assert row["next_apy_share"] == pytest.approx(10_000_000 / 200_000_000)


def test_leaving_retiring_or_coming_back_late_is_not_a_resign() -> None:
    left = [_contract("a", "SEA", 2018, [2018, 2019]), _contract("b", "KC", 2020, [2020])]
    retired = [_contract("a", "SEA", 2018, [2018, 2019], status="Retired")]
    late = [_contract("a", "SEA", 2018, [2018, 2019]), _contract("b", "SEA", 2021, [2021])]
    for contracts in (left, retired, late):
        events = _events(contracts)
        assert events[events["season"] == 2019]["resigned"].tolist() == [0]  # noqa: PLR2004 - the first deal's end


def test_a_tag_is_a_resign_and_practice_deals_never_count() -> None:
    tagged = [_contract("a", "CIN", 2020, [2020, 2021, 2022, 2023]),
              _contract("b", "CIN", 2024, [2024], kind="Franchise")]  # fmt: skip
    practice = [_contract("a", "SEA", 2018, [2018, 2019]), _contract("b", "SEA", 2020, [2020], kind="Practice")]
    assert list(_events(tagged)["resigned"]) == [1, 0]
    assert list(_events(practice)["resigned"]) == [0]


def test_deals_that_ended_some_other_way_are_not_events() -> None:
    for status in ("Terminated", "Traded", "Renegotiated", "Claimed"):
        assert _events([_contract("a", "SEA", 2018, [2018, 2019], status=status)]).empty
    assert _events([_contract("a", "SEA", 2010, [2010, 2011])]).empty  # before the season inputs


def test_features_read_worth_age_space_and_tenure() -> None:
    first = _contract("a", "DET", 2016, [2016, 2017], apy=5_000_000.0)
    second = _contract("b", "DET", 2018, [2018, 2019], apy=20_000_000.0)
    teammate = _contract("c", "DET", 2019, [2019, 2020], player="00-2", status="Active", cap_number=50_000_000.0)
    events = _events([first, second, teammate]).set_index("season")
    row = events.loc[2019]
    assert row["v"] == pytest.approx(0.8)
    assert row["age"] == pytest.approx(26.0)
    assert row["apy_share"] == pytest.approx(0.1)
    assert row["space_share"] == pytest.approx(1 - 50_000_000 / 200_000_000)
    assert row["tenure"] == 4  # noqa: PLR2004 - 2016 to 2019 with Detroit
    assert row["group"] == "WR"


def _synthetic(n: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    v = rng.uniform(0, 1.2, n)
    age = rng.uniform(22, 34, n)
    logit = -2.0 + 4.0 * v - 0.15 * (age - 27)
    resigned = (rng.uniform(0, 1, n) < 1 / (1 + np.exp(-logit))).astype(int)
    positions = rng.choice(["WR", "CB", "QB"], n)
    groups = {"WR": "WR", "CB": "DB", "QB": "QB"}
    return pd.DataFrame({
        "position": positions, "group": [groups[p] for p in positions],
        "kind": rng.choice(["veteran", "r1", "undrafted"], n), "age": age, "v": v,
        "apy_share": rng.uniform(0.003, 0.1, n), "space_share": rng.uniform(0, 0.3, n),
        "tenure": rng.integers(1, 8, n), "resigned": resigned, "season": 2015,
        "share": 0.8 * v, "share_prev": 0.7 * v, "starter": (v > _STARTER_V).astype(float), "rank": 1.3 - v,
        "guarantee_share": rng.uniform(0, 0.2, n), "first_round": 0.0, "option": 0.0,
        "next_apy_share": np.where(resigned == 1, 0.005 + 0.05 * v, np.nan),
    })  # fmt: skip


def test_the_model_reads_worth_and_the_gate_measures_skill_and_slope() -> None:
    train, holdout = _synthetic(4000, 1), _synthetic(2000, 2)
    model = fit_model(train)
    probe = holdout.head(2).assign(v=[0.1, 1.1], age=27.0, kind="veteran", group="WR", position="WR")
    low, high = model.predict(probe)
    assert high > low
    gate = judge_gate(model.predict(holdout), train, holdout)
    assert gate.skill > 0.1  # noqa: PLR2004 - the preregistered floor
    assert 0.8 <= gate.slope <= 1.2  # noqa: PLR2004 - the preregistered band
    assert gate.passed


def test_a_flat_model_fails_the_gate() -> None:
    train, holdout = _synthetic(2000, 3), _synthetic(1000, 4)
    flat = np.full(len(holdout), train["resigned"].mean())
    assert not judge_gate(flat, train, holdout).passed


def test_the_new_deal_costs_more_for_more_worth() -> None:
    rows = _synthetic(3000, 6)
    apy = fit_apy(rows)
    probe = rows.head(2).assign(v=[0.1, 1.1], age=27.0, position="WR", group="WR")
    cheap, dear = apy.predict(probe)
    assert dear > cheap >= apy.floor
    assert apy_mae(apy, rows) < 0.01  # noqa: PLR2004 - the synthetic share has no noise


def test_payloads_round_trip() -> None:
    train = _synthetic(1500, 7)
    model = fit_model(train)
    assert type(model).from_payload(model.payload()).predict(train.head(5)) == pytest.approx(
        model.predict(train.head(5))
    )


@pytest.mark.parametrize(
    ("end", "expected"),
    [
        (2026, (0.5, 0.5, 0.5, 0.0, 0.0)),
        (2027, (1.0, 0.5, 0.5, 0.5, 0.0)),
        (2028, (1.0, 1.0, 0.5, 0.5, 0.5)),
        (2030, (1.0, 1.0, 1.0, 1.0, 0.5)),
    ],
)
def test_a_club_holds_p_of_his_three_seasons_after_the_end(end: int, expected: tuple[float, ...]) -> None:
    seasons = (2027, 2028, 2029, 2030, 2031)
    covered = tuple(s <= end for s in seasons)
    assert held_after(seasons, covered, end, 0.5) == expected
    assert math.isclose(sum(held_after(seasons, covered, end, 0.0)), sum(covered))


def test_the_gate_summary_splits_train_and_holdout() -> None:
    events = pd.concat([_synthetic(3000, 8).assign(season=2016), _synthetic(1500, 9).assign(season=2023)])
    summary = resign_gate(events)
    assert summary["gate"]["n_train"] == 3000  # noqa: PLR2004
    assert summary["gate"]["n_holdout"] == 1500  # noqa: PLR2004
    assert summary["passed"] is True
    assert summary["apy"]["holdout_n"] > 0


def test_the_record_names_the_fallback_only_off_the_model() -> None:
    record = GateRecord(frozenset(), 0.0, {}, (FallbackPiece("trade:margin", "x"),))
    failed = record.with_resign(passed=False)
    assert [f.piece for f in failed.fallbacks] == ["trade:margin", RESIGN_PIECE]
    assert failed.fallbacks[-1].label == RESIGN_LABEL
    passed = failed.with_resign(passed=True)
    assert passed.resign_model
    assert [f.piece for f in passed.fallbacks] == ["trade:margin"]
    assert GateRecord.from_payload(passed.payload()) == passed
    assert [f.piece for f in record.for_pack().fallbacks] == ["trade:margin", RESIGN_PIECE]
    assert passed.for_pack() == passed


def test_pending_free_agents_are_deals_ending_the_season_before_the_draft() -> None:
    ending = _contract("a", "SEA", 2023, [2023, 2024, 2025, 2026], status="Active")
    ending_active = ContractView(**{**ending.__dict__, "active": True})
    extended = ContractView(**{**ending_active.__dict__, "contract_id": "b", "player_id": "00-2"})
    practice = ContractView(
        **{**ending_active.__dict__, "contract_id": "c", "player_id": "00-3", "contract_type": "Practice"}
    )
    later = _contract("d", "SEA", 2024, [2024, 2025, 2026, 2027], player="00-4", status="Active")
    contracts = [ending_active, extended, practice, later]
    pending = pending_contracts(contracts, 2027, {"00-2": extended}, live=True)
    assert set(pending) == {"00-1"}
    assert pending_contracts([ending], 2027, {}, live=True) == {}  # the source no longer calls it active


def test_reads_price_the_new_deal_at_the_next_cap_and_skip_ends_past_the_horizon() -> None:
    rows = _synthetic(2000, 10)
    fits = ResignFits("fallback", fit_fallback(rows), fit_apy(rows), len(rows), SeasonReads.of(_values()))
    seasons = (2027, 2028, 2029, 2030, 2031)
    caps = {**_CAPS, 2027: 300_000_000.0}
    season_read = SeasonRead(0.8, 0.7, True, 0.2)
    soon = Expiry(_contract("a", "SEA", 2023, [2023, 2024, 2025, 2026]), "WR", 2026, 0.9, 27.0, season_read)
    late = Expiry(
        _contract("b", "SEA", 2027, [2027, 2028, 2029, 2030, 2031], player="00-2"), "WR", 2031, 0.9, 27.0, season_read
    )
    reads = read_resigns(fits, [soon, late], ClubBooks([soon.contract, late.contract]), caps, seasons)
    assert set(reads) == {"00-1"}
    read = reads["00-1"]
    assert read.seasons == (2027, 2028, 2029)
    assert 0.0 < read.probability < 1.0
    frame = pd.DataFrame([{"group": "WR", "v": 0.9, "age": 27.0}])
    assert read.expected_apy == pytest.approx(float(fits.apy.predict(frame)[0]) * 300_000_000.0)
    assert read.payload()["expected_apy"] == round(read.expected_apy)
