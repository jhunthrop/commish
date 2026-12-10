"""The pack's value pieces (Lane 312, preregistration 1.1, 1.5 to 1.8, contracts §2): the cap projection, the
dollar line, the rookie scale by season, the future pick spread, needs and windows, the frame's dead money
and the GM margin's direction."""

from datetime import date

import pandas as pd
import pytest

from research.draftsim.value.frame import Frame, PickAsset, PlayerAsset, accepts, frame_gain
from research.draftsim.value.future_picks import (
    Persistence,
    expected_slot,
    fit_persistence,
    future_pick_surplus,
    win_percentages,
)
from research.draftsim.value.gm import TradeAsset, margins, up_biases
from research.draftsim.value.money import MIN_CONTRACTS, PricedContract, fit_dollar_lines, project_caps
from research.draftsim.value.prospects import rookie_cap_by_season
from research.draftsim.value.teams import (
    NEED_CEILING,
    NEED_FLOOR,
    NEED_SEASON_WEIGHTS,
    SPECIALIST_NEED_CEILING,
    CapLine,
    RosterPlayer,
    cap_ledger,
    league_medians,
    need_of,
    needs,
    position_values,
    roster_worth,
    season_weights,
    windows,
)
from research.draftsim.value.teams_codes import NFLVERSE_TEAMS, POSITIONS, STARTERS, current_team_code

_HORIZON = 5
_TEAMS = 32
_CAP_2026 = 300.0
_GROWTH = 1.1
_ROOKIE_TOTAL = 40_000_000
_ROOKIE_YEAR_ONE = 8_000_000
_MIDDLE = 16.5
_M0 = 2.0


def test_team_codes_fold_every_spelling() -> None:
    assert len(NFLVERSE_TEAMS) == _TEAMS
    assert [current_team_code(c) for c in ("GNB", "STL", "SDG", "OAK", "LAR", "WAS")] == [
        "GB",
        "LA",
        "LAC",
        "LV",
        "LA",
        "WAS",
    ]


def test_cap_projection_skips_the_pandemic_years() -> None:
    known = {2019: 188.2, 2020: 198.2, 2021: 182.5, 2022: 208.2, 2023: 224.8, 2024: 255.4, 2025: 279.2}
    known |= {2026: _CAP_2026}
    caps, growth = project_caps(known, [2026, 2027, 2028])
    assert caps[2026] == _CAP_2026
    ratios = sorted(known[y] / known[y - 1] for y in (2020, 2023, 2024, 2025, 2026))
    assert growth == pytest.approx(ratios[2])
    assert caps[2028] == pytest.approx(_CAP_2026 * growth**2)


def test_dollar_line_rises_and_pools_thin_positions() -> None:
    contracts = [PricedContract("WR", x / 10, 0.01 + 0.05 * x / 10) for x in range(MIN_CONTRACTS + 5)]
    contracts += [PricedContract("LS", 0.5, 0.005)] + [
        PricedContract(pos, 0.5, 0.02) for pos in POSITIONS for _ in range(2)
    ]
    lines = fit_dollar_lines(contracts)
    assert lines["WR"].b == pytest.approx(0.05, abs=0.005)
    assert not lines["WR"].pooled
    assert lines["LS"].pooled
    assert lines["WR"].share(1.5) > lines["WR"].share(0.5)


def test_rookie_scale_steps_sum_to_the_total() -> None:
    by_season = rookie_cap_by_season(_ROOKIE_TOTAL, _ROOKIE_YEAR_ONE, _HORIZON)
    assert sum(by_season) == pytest.approx(_ROOKIE_TOTAL, abs=4)
    assert by_season[0] == _ROOKIE_YEAR_ONE
    assert by_season[4] == 0
    assert by_season == [*sorted(by_season[:4]), 0]


def _games() -> pd.DataFrame:
    rows = []
    for season in (2020, 2021, 2022):
        for i, team in enumerate(NFLVERSE_TEAMS):
            other = NFLVERSE_TEAMS[(i + 1) % _TEAMS]
            home_wins = (i + season) % 3 != 0
            rows.append({"season": season, "home_team": team, "away_team": other,
                         "home_score": 20 if home_wins else 10, "away_score": 10 if home_wins else 20})  # fmt: skip
    return pd.DataFrame(rows)


def test_future_pick_regresses_to_the_middle_and_shifts() -> None:
    persistence = fit_persistence(win_percentages(_games()))
    assert -1 <= persistence.rho <= 1
    fixed = Persistence(0.5, 4.0, (2020,))
    assert expected_slot(1.0, 2, fixed) == pytest.approx(_MIDDLE - 0.25 * 15.5)
    slot_value = {n: (10.0 - n / 30, 5.0, 0.0, 0.0, 0.0) for n in range(1, 225)}
    expected, surplus = future_pick_surplus(1, 2, 1.0, fixed, slot_value, _HORIZON)
    assert surplus[:2] == [0.0, 0.0]
    assert surplus[2] > 0
    assert 1 < expected < _MIDDLE


def _player(team: str, pos: str, worth: float) -> RosterPlayer:
    return RosterPlayer(f"{team}-{pos}-{worth}", team, pos, (worth,) * _HORIZON, (1.0,) * _HORIZON)


_DEPTH = {pos: (1.0,) * STARTERS[pos] + (0.5, 0.25, 0.0) for pos in POSITIONS}


def test_needs_are_bounded_and_point_the_right_way() -> None:
    players = [_player(t, "QB", 20.0) for t in NFLVERSE_TEAMS[1:]] + [_player(NFLVERSE_TEAMS[0], "QB", 2.0)]
    players += [_player(NFLVERSE_TEAMS[1], "QB", 30.0)]
    table = needs(players, NFLVERSE_TEAMS, _DEPTH)
    assert table[NFLVERSE_TEAMS[0]]["QB"] > 1.0
    assert all(NEED_FLOOR <= v <= NEED_CEILING for row in table.values() for v in row.values())
    assert table[NFLVERSE_TEAMS[2]]["LS"] == SPECIALIST_NEED_CEILING  # nobody holds one: every team at zero


def test_the_league_median_and_a_clubs_holdings_give_its_need() -> None:
    """Lane 324: the engine reads need live from the median the pack carries, by the same rule."""
    players = [_player(t, "QB", 10.0 + i) for i, t in enumerate(NFLVERSE_TEAMS)]
    typical = league_medians(players, NFLVERSE_TEAMS, _DEPTH)
    table = needs(players, NFLVERSE_TEAMS, _DEPTH)
    for team in NFLVERSE_TEAMS:
        own = position_values(players, team, _DEPTH)
        assert all(table[team][pos] == need_of(pos, own[pos], typical[pos]) for pos in POSITIONS)
    assert need_of("QB", 4.0, 16.0) == NEED_CEILING  # (16 / 4) ^ 0.5 = 2, bounded
    assert need_of("QB", 25.0, 16.0) == pytest.approx((16.0 / 25.0) ** 0.5)
    assert need_of("K", 0.0, 2.0) == SPECIALIST_NEED_CEILING


def test_depth_weights_count_backups_by_their_slot() -> None:
    team = NFLVERSE_TEAMS[0]
    players = [_player(team, "QB", 10.0), _player(team, "QB", 4.0), _player(team, "QB", 2.0)]
    weighted = 10.0 + 0.5 * 4.0 + 0.25 * 2.0
    assert position_values(players, team, _DEPTH)["QB"] == pytest.approx(weighted * sum(NEED_SEASON_WEIGHTS))


def test_a_club_holds_part_of_an_expiring_players_worth() -> None:
    team = NFLVERSE_TEAMS[0]
    expiring = RosterPlayer("x", team, "QB", (10.0,) * _HORIZON, (1.0, 0.4, 0.4, 0.4, 0.0))
    assert expiring.held_worth(1) == pytest.approx(4.0)
    assert roster_worth([expiring], [team], 1)[team] == pytest.approx(4.0)


def test_the_ledger_carries_expected_resigns_beside_the_space() -> None:
    lines = [CapLine("ARI", 2027, 100.0, dead=False), CapLine("ARI", 2027, 10.0, dead=True)]
    ledger = cap_ledger(lines, ["ARI"], [2027], [300.0], {("ARI", 2027): 25.4})
    assert ledger["ARI"][0] == {"season": 2027, "committed_top51": 100, "dead": 10, "space": 190,
                                "expected_resigns": 25}  # fmt: skip


def test_windows_and_deflated_weights() -> None:
    worth = {team: float(i) for i, team in enumerate(NFLVERSE_TEAMS)}
    table = windows(worth)
    assert table[NFLVERSE_TEAMS[-1]] == "contend"
    assert table[NFLVERSE_TEAMS[0]] == "rebuild"
    assert sum(1 for w in table.values() if w == "middle") == _TEAMS - 20
    caps = [_CAP_2026 * _GROWTH**k for k in range(_HORIZON)]
    weights = season_weights("middle", caps)
    assert weights[0] == 1.0
    assert weights[1] == pytest.approx(0.9 / _GROWTH, abs=1e-4)


def test_frame_charges_the_senders_bonus_once() -> None:
    frame = Frame((1.0,) * _HORIZON, {"WR": 1.5})
    wr = PlayerAsset("w", "WR", (20.0,) * _HORIZON, (15e6,) * 2 + (0.0,) * 3, (5e6,) * 2 + (0.0,) * 3,
                     (True, True, False, False, False))  # fmt: skip
    receiving = frame_gain(frame, [wr], [])
    assert receiving == pytest.approx(2 * 1.5 * (20.0 - 10.0))
    sending = frame_gain(frame, [], [wr])
    assert sending == pytest.approx(-2 * 1.5 * (20.0 - 15.0) - 10.0)
    pick = PickAsset("p", (1.0, 1.0, 0.0, 0.0, 0.0))
    assert accepts(frame, 1.5, [pick], []) is True
    assert accepts(frame, 2.0, [pick], []) is False


def test_margin_falls_for_an_overpayer() -> None:
    table = margins(_M0, {"CHI": [3.0, 3.0, 3.0, 3.0, 3.0], "DAL": [-4.0] * 20}, ["CHI", "DAL", "TEN"])
    assert table["TEN"] == pytest.approx(_M0)
    assert table["CHI"] < table["TEN"] < table["DAL"]
    assert table["DAL"] <= 2 * _M0


def test_up_bias_reads_who_got_the_earlier_pick() -> None:
    day = date(2024, 4, 25)
    assets = [
        TradeAsset("1", day, 2024, "CHI", "DAL", "pick", None, 2024, 1, 10),
        TradeAsset("1", day, 2024, "DAL", "CHI", "pick", None, 2024, 1, 20),
        TradeAsset("1", day, 2024, "DAL", "CHI", "pick", None, 2024, 3, 80),
    ]
    biases = up_biases(assets, ["CHI", "DAL"])
    assert biases["DAL"] > 0 > biases["CHI"]
