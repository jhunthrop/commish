"""The draft order (Lane 311): a tie counts half, strength of schedule breaks a level record, a division pair
falls to head-to-head, an unbroken tie is a flagged coin, playoff clubs go by their exit round, a mid-season
order is not final, a traded pick lists its owner, and the real 2025 round one comes back from the stored
2024 games (real rows cut from nflverse's games.csv on 2026-12-09)."""

import csv
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Final

import pytest

from research.draftsim.draft_order import (
    COIN,
    DraftOrder,
    OwnedPick,
    RoundOneSlot,
    build_order,
    round_one,
)
from research.draftsim.standings import STALE_GAMES_DAYS, GameResult, check_games_fresh, team_records_from_games
from research.errors import StaleDataError
from research.pipeline.nflverse.franchises import current_team_code
from research.tests.nflverse_fixtures import TESTDATA

_SEASON: Final = 2026
_NOW: Final = datetime(2026, 12, 9, 5, 0, tzinfo=UTC)
_FIXTURE: Final = TESTDATA.parent / "draftsim" / "games_2024.csv"
# The 2025 draft's round one by original club (before the draft-week trades), as the league published it.
_REAL_2025: Final = (
    "TEN", "CLE", "NYG", "NE", "JAX", "LV", "NYJ", "CAR", "NO", "CHI", "SF", "DAL", "MIA", "IND", "ATL", "ARI",
    "CIN", "SEA", "TB", "DEN", "PIT", "LAC", "GB", "MIN", "HOU", "LA", "BAL", "DET", "WAS", "BUF", "KC", "PHI",
)  # fmt: skip
_WILD_CARD_SLOTS: Final = range(19, 25)
_PICKS_IN_ROUND: Final = 32


def _game(week: int, away: str, home: str, score: tuple[int, int] | None = (0, 7)) -> GameResult:
    away_score, home_score = (None, None) if score is None else score
    return GameResult(
        f"g{week}{away}{home}", _SEASON, "REG", week, date(2026, 9, 7 + week), home, away, home_score, away_score
    )


def _teams(slots: list[RoundOneSlot]) -> list[str]:
    return [slot.team for slot in slots]


def test_ties_count_half() -> None:
    games = [_game(1, "ARI", "BAL", (7, 7)), _game(2, "ARI", "CHI", (7, 0)), _game(3, "BAL", "DAL", (0, 7))]
    records = team_records_from_games(games, _SEASON, _NOW)
    assert (records["ARI"].wins, records["ARI"].ties, records["ARI"].losses) == (1, 1, 0)
    slots, _ = round_one(games, _SEASON, _NOW, ("ARI", "BAL"))
    assert _teams(slots) == ["BAL", "ARI"]


def test_sos_breaks_tie() -> None:
    # CHI and BUF are both 1-1; CHI's opponents are 1-3 together, BUF's 3-1, so CHI picks first.
    games = [
        _game(1, "CHI", "ARI", (7, 0)), _game(2, "CHI", "ATL", (0, 7)), _game(3, "ARI", "CAR", (0, 7)),
        _game(1, "BUF", "DEN", (7, 0)), _game(2, "BUF", "DET", (0, 7)), _game(3, "DEN", "GB", (7, 0)),
        _game(4, "ATL", "HOU", (0, 7)), _game(4, "DET", "IND", (7, 0)),
    ]  # fmt: skip
    slots, _ = round_one(games, _SEASON, _NOW, ("BUF", "CHI"))
    assert _teams(slots) == ["CHI", "BUF"]
    assert slots[0].tie_broken_by == "strength_of_schedule"


def test_division_tiebreak_h2h() -> None:
    games = [
        _game(1, "MIA", "BUF", (0, 7)), _game(2, "NYG", "BUF", (7, 0)), _game(3, "DAL", "MIA", (0, 7)),
        _game(4, "NYG", "PHI", (0, 7)), _game(4, "WAS", "DAL", (0, 7)),
    ]  # fmt: skip
    slots, _ = round_one(games, _SEASON, _NOW, ("BUF", "DAL", "MIA", "NYG", "PHI", "WAS"))
    order = _teams(slots)
    assert order.index("MIA") < order.index("BUF")
    assert next(s for s in slots if s.team == "MIA").tie_broken_by == "head_to_head"


def test_coin_flip_flagged() -> None:
    slots, _ = round_one([], _SEASON, _NOW, ("BAL", "ARI"))
    assert _teams(slots) == ["ARI", "BAL"]
    assert {s.tie_broken_by for s in slots} == {COIN}


def _fixture_games() -> list[GameResult]:
    with _FIXTURE.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    return [
        GameResult(
            game_id=r["game_id"],
            season=int(r["season"]),
            game_type=r["game_type"],
            week=int(r["week"]),
            gameday=date.fromisoformat(r["gameday"]),
            home=current_team_code(r["home_team"]),
            away=current_team_code(r["away_team"]),
            home_score=int(r["home_score"]) if r["home_score"] else None,
            away_score=int(r["away_score"]) if r["away_score"] else None,
        )
        for r in rows
    ]


def _order_2025(now: datetime) -> DraftOrder:
    slots, final = round_one(_fixture_games(), 2024, now)
    return build_order(2025, slots, final, [])


def test_order_matches_2025_draft() -> None:
    order = _order_2025(datetime(2025, 4, 1, tzinfo=UTC))
    assert order.final
    assert tuple(p.original_team for p in order.picks if p.round == 1) == _REAL_2025
    assert len(order.picks) == _PICKS_IN_ROUND * 7


def test_playoff_teams_by_exit_round() -> None:
    first = [p.original_team for p in _order_2025(datetime(2025, 4, 1, tzinfo=UTC)).picks if p.round == 1]
    assert first[-2:] == ["KC", "PHI"]
    assert set(first[_WILD_CARD_SLOTS.start - 1 : _WILD_CARD_SLOTS.stop - 1]) == {
        "TB",
        "DEN",
        "PIT",
        "LAC",
        "GB",
        "MIN",
    }


def test_midseason_not_final() -> None:
    order = _order_2025(datetime(2024, 11, 20, tzinfo=UTC))
    assert not order.final
    first = [p.original_team for p in order.picks if p.round == 1]
    assert len(first) == _PICKS_IN_ROUND


def test_owner_from_ownership() -> None:
    slots, final = round_one(_fixture_games(), 2024, datetime(2025, 4, 1, tzinfo=UTC))
    owned = [OwnedPick(r, t, 0, t, None) for r in range(1, 8) for t in _REAL_2025]
    owned = [OwnedPick(1, "TEN", 0, "CHI", None) if (p.round, p.original_team) == (1, "TEN") else p for p in owned]
    owned.append(OwnedPick(3, "BAL", 1, "BAL", 101))
    order = build_order(2025, slots, final, owned)
    first = order.picks[0]
    assert (first.original_team, first.owner_team) == ("TEN", "CHI")
    third = [p for p in order.picks if p.round == 3]  # noqa: PLR2004 - the compensatory round
    assert third[-1].comp and third[-1].original_team == "BAL"
    assert len(third) == _PICKS_IN_ROUND + 1


def test_stale_games_fail_in_season() -> None:
    """Lane 322: the 2024 schedule with scores through week eight only, read on 2024-11-20 (week 12), is
    behind."""
    last_week: Final = 8
    games = [
        g if g.week <= last_week else replace(g, home_score=None, away_score=None)
        for g in _fixture_games()
        if g.game_type == "REG"
    ]
    with pytest.raises(StaleDataError, match="days before 2024-11-20"):
        check_games_fresh(games, 2024, datetime(2024, 11, 20, tzinfo=UTC))


def test_fresh_games_pass() -> None:
    """Up to date in season, after the season and before it, the stored 2024 games pass."""
    for now in (datetime(2024, 11, 20, tzinfo=UTC), datetime(2025, 4, 1, tzinfo=UTC), datetime(2024, 8, 1, tzinfo=UTC)):
        check_games_fresh(_fixture_games(), 2024, now)


def test_stale_past_nine_days() -> None:
    """The last score STALE_GAMES_DAYS days back passes; a day more fails."""
    games = [_game(1, "ARI", "BAL"), _game(9, "ARI", "CHI", None)]
    played = games[0].gameday
    check_games_fresh(games, _SEASON, datetime.combine(played + timedelta(days=STALE_GAMES_DAYS), time(12), UTC))
    with pytest.raises(StaleDataError):
        check_games_fresh(
            games, _SEASON, datetime.combine(played + timedelta(days=STALE_GAMES_DAYS + 1), time(12), UTC)
        )


def test_level_clubs_rotate_in_later_rounds() -> None:
    order = _order_2025(datetime(2025, 4, 1, tzinfo=UTC))
    first = [p.original_team for p in order.picks if p.round == 1][:3]
    second = [p.original_team for p in order.picks if p.round == 2][:3]  # noqa: PLR2004
    assert first == ["TEN", "CLE", "NYG"]
    assert second == ["CLE", "NYG", "TEN"]
