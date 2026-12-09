"""Re-sign round 2 (Lane 320, round 2 preregistration): the new features, the trees, the fallback's cells and the
specialists' need bounds."""

from collections.abc import Sequence

import numpy as np
import pandas as pd
import pytest

from research.draftsim.value.build import Projected, projected_pools
from research.draftsim.value.load import ContractLine, ContractView
from research.draftsim.value.resign import (
    FALLBACK_PSEUDO_EVENTS,
    fit_fallback,
    fit_model,
    fit_trees,
    judge_gate,
    rank_band,
)
from research.draftsim.value.resign_events import labeled_events
from research.draftsim.value.resign_gate import resign_gate
from research.draftsim.value.resign_reads import SeasonReads, scaled_rank
from research.draftsim.value.teams import (
    NEED_CEILING,
    NEED_FLOOR,
    SPECIALIST_NEED_CEILING,
    SPECIALIST_NEED_FLOOR,
    SPECIALISTS,
    RosterPlayer,
    needs,
)
from research.draftsim.value.teams_codes import NFLVERSE_TEAMS, POSITIONS, STARTERS

_CAPS = dict.fromkeys(range(2010, 2032), 200_000_000.0)
_HORIZON = 5


def _contract(  # noqa: PLR0913 - a contract's fields, each test names the few it needs
    cid: str,
    team: str,
    signed: int,
    seasons: Sequence[int],
    *,
    player: str = "00-1",
    kind: str = "UFA",
    overall: int | None = None,
    guaranteed: float = 0.0,
    position: str = "QB",
) -> ContractView:
    lines = {s: ContractLine(s, team, 1.0, 1.0, 0.0, 0.0, False) for s in seasons}
    return ContractView(cid, player, 1, "Player", position, team, signed, len(seasons), 10_000_000.0, None, False,
                        lines, kind, "Expired", overall, guaranteed)  # fmt: skip


def _row(player: str, season: int, team: str, snaps: int, v: float) -> dict[str, object]:
    return {"player_id": player, "season": season, "team": team, "pos": "QB", "position": "QB", "V": v,
            "share": snaps / 1000, "age": 28.0, "games": 17, "offense_snaps": snaps, "defense_snaps": 0,
            "st_snaps": 0, "team_offense_snaps": 1000, "team_defense_snaps": 1000, "team_st_snaps": 400}  # fmt: skip


def _league() -> pd.DataFrame:
    """Season 2020: a starter and a backup at Detroit, a better quarterback at Buffalo. 2019: the starter only."""
    return pd.DataFrame([
        _row("00-1", 2019, "DET", 600, 0.5), _row("00-1", 2020, "DET", 900, 0.8), _row("00-2", 2020, "DET", 100, 0.1),
        _row("00-3", 2020, "BUF", 1000, 1.2),
    ])  # fmt: skip


def test_reads_give_share_both_seasons_the_starter_and_the_rank() -> None:
    reads = SeasonReads.of(_league())
    starter, backup = reads.read("00-1", "QB", 2020), reads.read("00-2", "QB", 2020)
    assert (starter.share, starter.share_prev, starter.starter) == pytest.approx((0.9, 0.6, True))
    assert not backup.starter
    assert starter.rank == pytest.approx(2 / 32)
    assert backup.rank == pytest.approx(3 / 32)
    absent = reads.read("00-9", "QB", 2020)
    assert (absent.share, absent.share_prev, absent.starter) == (0.0, 0.0, False)
    assert absent.rank == pytest.approx(4 / 32)  # one past the last of the three


def test_scaled_rank_counts_only_better_worth_and_scales_by_starters() -> None:
    pool = np.array([0.1, 0.5, 0.5, 0.9])
    assert scaled_rank(0.5, pool, "QB") == pytest.approx(2 / 32)
    assert scaled_rank(0.5, pool, "WR") == pytest.approx(2 / (32 * STARTERS["WR"]))
    assert scaled_rank(2.0, pool, "QB") == pytest.approx(1 / 32)


def test_events_carry_guarantee_first_round_and_the_option() -> None:
    rookie = _contract("a", "DET", 2016, range(2016, 2021), kind="Drafted", overall=10, guaranteed=20_000_000.0)
    declined = _contract("b", "DET", 2016, range(2016, 2020), player="00-2", kind="Drafted", overall=10)
    late_round = _contract("c", "DET", 2016, range(2016, 2021), player="00-3", kind="Drafted", overall=90)
    events = labeled_events([rookie, declined, late_round], _league(), _CAPS, range(2013, 2026)).set_index("player_id")
    assert events.loc["00-1", "guarantee_share"] == pytest.approx(0.1)
    assert tuple(events.loc["00-1", ["first_round", "option", "starter"]]) == (1.0, 1.0, 1.0)
    assert tuple(events.loc["00-2", ["first_round", "option"]]) == (1.0, 0.0)
    assert tuple(events.loc["00-3", ["first_round", "option"]]) == (0.0, 0.0)
    assert events.loc["00-1", "share"] == pytest.approx(0.9)
    assert events.loc["00-1", "rank"] == pytest.approx(2 / 32)


def _synthetic(n: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    starter = rng.integers(0, 2, n).astype(float)
    v = rng.uniform(0, 1.2, n)
    age = rng.uniform(22, 34, n)
    logit = -2.0 + 3.0 * v + 1.0 * starter - 0.15 * (age - 27)
    resigned = (rng.uniform(0, 1, n) < 1 / (1 + np.exp(-logit))).astype(int)
    positions = rng.choice(["WR", "CB", "QB"], n)
    groups = {"WR": "WR", "CB": "DB", "QB": "QB"}
    return pd.DataFrame({
        "position": positions, "group": [groups[p] for p in positions],
        "kind": rng.choice(["veteran", "r1", "undrafted"], n), "age": age, "v": v,
        "apy_share": rng.uniform(0.003, 0.1, n), "space_share": rng.uniform(0, 0.3, n),
        "tenure": rng.integers(1, 8, n), "share": v * 0.8, "share_prev": v * 0.7, "starter": starter,
        "guarantee_share": rng.uniform(0, 0.2, n), "first_round": rng.integers(0, 2, n).astype(float),
        "option": 0.0, "rank": (1.3 - v) * 1.5, "resigned": resigned, "season": 2015,
        "next_apy_share": np.where(resigned == 1, 0.005 + 0.05 * v, np.nan),
    })  # fmt: skip


def test_the_trees_rise_with_worth_and_pass_on_a_real_signal() -> None:
    train, holdout = _synthetic(4000, 1), _synthetic(2000, 2)
    trees = fit_trees(train)
    probe = pd.concat([holdout.head(1)] * 3).assign(v=[0.1, 0.6, 1.1], share=[0.1, 0.5, 0.9], rank=[1.8, 1.0, 0.3])
    low, mid, high = trees.predict(probe)
    assert low <= mid <= high
    assert judge_gate(trees.predict(holdout), train, holdout).passed
    assert trees.payload()["monotone"] == {"v": 1, "share": 1, "share_prev": 1, "rank": -1}


def test_the_logistic_reads_the_round2_features() -> None:
    train = _synthetic(3000, 3)
    model = fit_model(train)
    starts, sits = model.predict(train.head(1).assign(starter=1.0)), model.predict(train.head(1).assign(starter=0.0))
    assert starts[0] > sits[0]


@pytest.mark.parametrize(
    ("rank", "position", "band"),
    [(10, "QB", 0), (11, "QB", 1), (32, "QB", 1), (33, "QB", 2), (30, "WR", 0), (31, "WR", 1), (97, "WR", 2)],
)
def test_rank_bands_scale_with_starters(rank: int, position: str, band: int) -> None:
    assert rank_band(rank / (32 * STARTERS[position])) == band


def test_the_fallback_cells_are_group_starter_and_band_shrunk_by_three() -> None:
    train = _synthetic(3000, 5)
    table = fit_fallback(train)
    one = train.head(1).assign(position="WR", group="WR", starter=1.0, rank=0.2)
    assert table.cell_of(one.iloc[0]) == ("WR", 1, 0)
    n, k = table.counts[("WR", 1, 0)]
    rate = table.position_rates["WR"]
    assert table.predict(one)[0] == pytest.approx((k + FALLBACK_PSEUDO_EVENTS * rate) / (n + FALLBACK_PSEUDO_EVENTS))
    assert table.predict(one.assign(position="LS", group="ST"))[0] == pytest.approx(table.overall_rate)
    starters, sitters = table.predict(one), table.predict(one.assign(starter=0.0))
    assert starters[0] > sitters[0]


def test_the_gate_judges_the_trees_and_describes_the_rest() -> None:
    events = pd.concat([_synthetic(3000, 8).assign(season=2016), _synthetic(1500, 9).assign(season=2023)])
    summary = resign_gate(events)
    assert summary["primary"] == "trees"
    assert summary["passed"] is summary["gate"]["passed"]
    assert {"logistic", "fallback_on_holdout"} <= set(summary)
    assert summary["gate"]["n_holdout"] == 1500  # noqa: PLR2004


def test_a_future_expiry_ranks_among_the_projections_of_its_season() -> None:
    projections = {
        "a": Projected((1.0, 0.9), "QB", 0.9, 27.0, "A"),
        "b": Projected((0.5, 0.95), "QB", 0.5, 25.0, "B"),
        "c": Projected((0.4, 0.4), "XX", 0.4, 25.0, "C"),
    }
    pools = projected_pools(projections)
    assert set(pools) == {("QB", 0), ("QB", 1)}
    assert scaled_rank(0.9, pools["QB", 1], "QB") == pytest.approx(2 / 32)


def _player(team: str, pos: str, worth: float) -> RosterPlayer:
    return RosterPlayer(f"{team}-{pos}-{worth}", team, pos, (worth,) * _HORIZON, (1.0,) * _HORIZON)


_DEPTH = {pos: (1.0,) * STARTERS[pos] + (0.5, 0.25, 0.0) for pos in POSITIONS}


def test_specialists_needs_stay_inside_their_narrow_bounds() -> None:
    teams = NFLVERSE_TEAMS
    players = [_player(t, pos, 10.0) for t in teams[2:] for pos in ("K", "P", "QB")]
    players += [_player(teams[0], "K", 0.5), _player(teams[0], "P", 0.5), _player(teams[0], "QB", 0.5)]
    players += [_player(teams[1], "K", 80.0), _player(teams[1], "QB", 80.0)]
    table = needs(players, teams, _DEPTH)
    for pos in SPECIALISTS:
        column = [table[t][pos] for t in teams]
        assert all(SPECIALIST_NEED_FLOOR <= x <= SPECIALIST_NEED_CEILING for x in column)
    assert table[teams[0]]["K"] == SPECIALIST_NEED_CEILING
    assert table[teams[1]]["K"] == SPECIALIST_NEED_FLOOR
    assert table[teams[2]]["LS"] == SPECIALIST_NEED_CEILING  # nobody holds one
    assert (table[teams[0]]["QB"], table[teams[1]]["QB"]) == (NEED_CEILING, NEED_FLOOR)
    assert frozenset({"K", "P", "LS"}) == SPECIALISTS
    assert (SPECIALIST_NEED_FLOOR, SPECIALIST_NEED_CEILING) == (0.7, 1.0)  # never above neutral
