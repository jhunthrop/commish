"""The mock draft's season inputs (Lane 312): snaps per phase, club totals, the primary club, stat sums,
an unmapped PFR id kept and counted, a moved franchise folded onto today's code, postseason rows left out."""

from datetime import UTC, date, datetime

from research.draftsim.value.season_inputs import season_rows

_READ: datetime = datetime(2026, 12, 9, 12, tzinfo=UTC)
_LINEMAN_SNAPS = 240  # 60 + 50 + 130, the postseason 5 left out
_LINEMAN_GAMES = 3
_RAMS_SNAPS = 130
_CHARGERS_SNAPS = 110  # the most each game: 60, then 50
_QB_GAMES = 2


def _snap(game: str, pfr: str, team: str, offense: int, *, st: int = 0, kind: str = "REG") -> dict[str, str]:  # noqa: PLR0913 - one snap row's fields
    return {
        "game_id": game, "pfr_game_id": "201509130sdg", "season": "2015", "game_type": kind, "week": "1",
        "player": pfr, "pfr_player_id": pfr, "position": "T", "team": team, "offense_snaps": str(offense),
        "defense_snaps": "0", "st_snaps": str(st),
    }  # fmt: skip


def _stat(player: str, team: str, **stats: str) -> dict[str, str]:
    return {"player_id": player, "player_display_name": player, "position": "QB", "season_type": "REG",
            "team": team, "game_id": "g1", **stats}  # fmt: skip


def test_snaps_totals_and_primary_club() -> None:
    snaps = [
        _snap("g1", "AaaA00", "SD", 60, st=4),
        _snap("g1", "BbbB00", "SD", 30),
        _snap("g2", "AaaA00", "SD", 50),
        _snap("g3", "AaaA00", "STL", 130),
        _snap("g4", "AaaA00", "STL", 5, kind="POST"),
    ]
    rows, report = season_rows(2015, snaps, [], {"AaaA00": "00-1"}, {"00-1": date(1990, 1, 2)}, _READ)
    by_id = {row["player_id"]: row for row in rows}
    lineman = by_id["00-1"]
    assert lineman["team"] == "LA"  # STL folded, and STL has the most of his snaps
    assert lineman["offense_snaps"] == _LINEMAN_SNAPS
    assert lineman["games"] == _LINEMAN_GAMES
    assert lineman["team_offense_snaps"] == _RAMS_SNAPS
    assert lineman["birth_date"] == date(1990, 1, 2)
    assert by_id["pfr:BbbB00"]["team_offense_snaps"] == _CHARGERS_SNAPS
    assert report.unmapped_pfr_ids == 1


def test_stat_sums_and_stats_only_player() -> None:
    stats = [
        _stat("00-9", "KC", passing_epa="3.5", attempts="30"),
        {**_stat("00-9", "KC", passing_epa="1.5", attempts="NA"), "game_id": "g2"},
        {**_stat("00-9", "KC", passing_epa="9"), "season_type": "POST"},
    ]
    rows, report = season_rows(2015, [], stats, {}, {}, _READ)
    assert rows[0]["stats"] == {"attempts": 30.0, "passing_epa": 5.0}
    assert rows[0]["games"] == _QB_GAMES
    assert rows[0]["position"] == "QB"
    assert report.stats_only == 1
