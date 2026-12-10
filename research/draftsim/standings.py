"""EACH CLUB'S RECORD TO DATE (Lane 311), from the stored games (`nflverse_games`), for the draft order.

A game counts once it has a score and its day is on or before `now`; a tie is half a win. Percentages are
exact fractions so a tie on record is a tie, never a rounding accident. A club's schedule is every regular
season game it has, played or not (strength of schedule reads the whole schedule's opponents, as the league
does); its outcomes are the games played. Clubs are today's codes (a 2019 `OAK` game is `LV`'s).
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from fractions import Fraction
from typing import Final

from sqlalchemy import Connection, select

from research.db.schema import NFLVERSE_GAMES
from research.errors import StaleDataError
from research.pipeline.nflverse.franchises import DIVISION_OF, conference_of, current_team_code

REGULAR_SEASON: Final = "REG"
WIN: Final = Fraction(1)
TIE: Final = Fraction(1, 2)
LOSS: Final = Fraction(0)
# The longest a regular season goes between game days is a week (Thursday to Monday aside); past this many
# days without a new score the stored games are behind (Lane 322: a pack once ordered the draft from them).
STALE_GAMES_DAYS: Final = 9


@dataclass(frozen=True)
class GameResult:
    game_id: str
    season: int
    game_type: str
    week: int
    gameday: date
    home: str
    away: str
    home_score: int | None
    away_score: int | None

    def played_by(self, now: datetime) -> bool:
        return self.home_score is not None and self.away_score is not None and self.gameday <= now.date()

    def points_for(self, team: str) -> Fraction:
        """1 for a win, a half for a tie, 0 for a loss, from `team`'s side; only for a played game."""
        if self.home_score is None or self.away_score is None:
            raise ValueError(f"{self.game_id} has no result")
        mine, theirs = (self.home_score, self.away_score) if team == self.home else (self.away_score, self.home_score)
        return WIN if mine > theirs else TIE if mine == theirs else LOSS

    def opponent_of(self, team: str) -> str:
        return self.away if team == self.home else self.home


@dataclass(frozen=True)
class Outcome:
    opponent: str
    points: Fraction


def _pct(outcomes: Iterable[Outcome]) -> Fraction | None:
    listed = list(outcomes)
    return None if not listed else sum((o.points for o in listed), Fraction(0)) / len(listed)


@dataclass(frozen=True)
class TeamRecord:
    team: str
    schedule: tuple[str, ...]
    outcomes: tuple[Outcome, ...]

    def _count(self, points: Fraction) -> int:
        return sum(1 for outcome in self.outcomes if outcome.points == points)

    @property
    def wins(self) -> int:
        return self._count(WIN)

    @property
    def losses(self) -> int:
        return self._count(LOSS)

    @property
    def ties(self) -> int:
        return self._count(TIE)

    @property
    def games(self) -> int:
        return len(self.outcomes)

    @property
    def points(self) -> Fraction:
        return sum((outcome.points for outcome in self.outcomes), Fraction(0))

    def pct(self) -> Fraction:
        """Win percentage, ties half; 0 before a game is played."""
        return _pct(self.outcomes) or Fraction(0)

    def pct_where(self, keep: Callable[[str], bool]) -> Fraction | None:
        """Win percentage over the games against opponents `keep` accepts; None when there are none."""
        return _pct(outcome for outcome in self.outcomes if keep(outcome.opponent))

    def games_against(self, opponents: frozenset[str]) -> int:
        return sum(1 for outcome in self.outcomes if outcome.opponent in opponents)

    @property
    def division_pct(self) -> Fraction | None:
        return self.pct_where(lambda opponent: DIVISION_OF[opponent] == DIVISION_OF[self.team])

    @property
    def conference_pct(self) -> Fraction | None:
        return self.pct_where(lambda opponent: conference_of(opponent) == conference_of(self.team))

    @property
    def opponents_played(self) -> frozenset[str]:
        return frozenset(outcome.opponent for outcome in self.outcomes)


def team_records_from_games(games: Sequence[GameResult], season: int, now: datetime) -> dict[str, TeamRecord]:
    schedules: dict[str, list[str]] = defaultdict(list)
    outcomes: dict[str, list[Outcome]] = defaultdict(list)
    for game in sorted(games, key=lambda g: (g.gameday, g.game_id)):
        if game.season != season or game.game_type != REGULAR_SEASON:
            continue
        for team in (game.home, game.away):
            schedules[team].append(game.opponent_of(team))
            if game.played_by(now):
                outcomes[team].append(Outcome(game.opponent_of(team), game.points_for(team)))
    return {team: TeamRecord(team, tuple(schedules[team]), tuple(outcomes[team])) for team in sorted(schedules)}


def combined_pct(records: dict[str, TeamRecord], teams: Iterable[str]) -> Fraction:
    """The combined win percentage of `teams` (each counted as often as listed), ties half."""
    points = Fraction(0)
    games = 0
    for team in teams:
        record = records.get(team)
        if record is None:
            continue
        points += record.points
        games += record.games
    return Fraction(0) if games == 0 else points / games


def strength_of_schedule(records: dict[str, TeamRecord], team: str) -> Fraction:
    return combined_pct(records, records[team].schedule)


def strength_of_victory(records: dict[str, TeamRecord], team: str) -> Fraction:
    return combined_pct(records, (o.opponent for o in records[team].outcomes if o.points == WIN))


def load_games(conn: Connection, season: int) -> list[GameResult]:
    rows = conn.execute(
        select(
            NFLVERSE_GAMES.c.game_id,
            NFLVERSE_GAMES.c.season,
            NFLVERSE_GAMES.c.game_type,
            NFLVERSE_GAMES.c.week,
            NFLVERSE_GAMES.c.gameday,
            NFLVERSE_GAMES.c.home_team,
            NFLVERSE_GAMES.c.away_team,
            NFLVERSE_GAMES.c.home_score,
            NFLVERSE_GAMES.c.away_score,
        ).where(NFLVERSE_GAMES.c.season == season)
    ).all()
    return [
        GameResult(
            game_id=r.game_id,
            season=r.season,
            game_type=r.game_type,
            week=r.week,
            gameday=r.gameday,
            home=current_team_code(r.home_team),
            away=current_team_code(r.away_team),
            home_score=r.home_score,
            away_score=r.away_score,
        )
        for r in rows
    ]


def check_games_fresh(games: Sequence[GameResult], season: int, now: datetime) -> None:
    """Fails when, during `season`'s regular season, the latest scored regular-season game is more than
    STALE_GAMES_DAYS before `now`. The regular season runs from its first scheduled game day to
    STALE_GAMES_DAYS past its last; outside it, or with no schedule stored, there is nothing to check."""
    days = [game.gameday for game in games if game.season == season and game.game_type == REGULAR_SEASON]
    if not days:
        return
    today, first, last = now.date(), min(days), max(days)
    if not first <= today <= last + timedelta(days=STALE_GAMES_DAYS):
        return
    scored = [
        game.gameday
        for game in games
        if game.season == season and game.game_type == REGULAR_SEASON and game.played_by(now)
    ]
    latest = max(scored, default=first)
    if (today - latest).days > STALE_GAMES_DAYS:
        raise StaleDataError(
            f"the latest scored {season} regular-season game is {latest.isoformat()}, "
            f"{(today - latest).days} days before {today.isoformat()} (at most {STALE_GAMES_DAYS}): "
            "run the games ingest (research.draftsim --task games) before the order or the pack"
        )


def team_records(conn: Connection, season: int, now: datetime) -> dict[str, TeamRecord]:
    return team_records_from_games(load_games(conn, season), season, now)
