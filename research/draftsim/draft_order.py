"""THE DRAFT ORDER FROM THE STANDINGS (Lane 311): a pure function over the stored games and pick ownership.

Round one: clubs out of the playoffs first, the worst record first (a tie is half a win), then playoff clubs by
the round they went out in (wild card, divisional, conference, the Super Bowl loser, the winner last). Before
the playoff field is in the stored games (the regular season unfinished), every club is ordered on its record
to date and the order is not final; it is final once the Super Bowl has a result. A club still alive in the
playoffs sits with the clubs that will go out in its next round.

Clubs level on record: lower strength of schedule first; then, for clubs of one division, head-to-head,
division record, common games, conference record; of one conference, head-to-head, conference record,
common games (four or more); otherwise common games (four or more), strength of victory. The worse club on a
step picks first; when a step separates some but not all, the steps start again for the rest. Clubs no step
separates go alphabetically, marked `coin` so the product can say so. Head-to-head over several clubs is
each club's record in the games among them (a simplification of the league's sweep rule).

Rounds two to seven repeat round one, clubs level on record rotating one place each round, as the league
does. Compensatory picks follow the 32 picks of their round (three on) by their ruling's number. The owner
of each pick is `nfl_pick_ownership`'s; a draft with no stored ownership gives every club its own picks.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction
from typing import Final

from sqlalchemy import Connection, select

from research.db.schema import NFL_PICK_OWNERSHIP
from research.draftsim.standings import (
    GameResult,
    TeamRecord,
    check_games_fresh,
    load_games,
    strength_of_schedule,
    strength_of_victory,
    team_records_from_games,
)
from research.pipeline.nflverse.franchises import DIVISION_OF, NFLVERSE_TEAM_CODES, conference_of

ROUNDS: Final = 7
FIRST_COMP_ROUND: Final = 3
MIN_COMMON_GAMES: Final = 4
COIN: Final = "coin"
# Postseason game types in order; a loser of round i sits in segment i + 1. The Super Bowl winner is last.
PLAYOFF_ROUNDS: Final = ("WC", "DIV", "CON", "SB")
NOT_IN_PLAYOFFS: Final = 0
SUPER_BOWL_WINNER: Final = len(PLAYOFF_ROUNDS) + 1


@dataclass(frozen=True)
class OrderedPick:
    overall: int
    round: int
    pick_in_round: int
    original_team: str
    owner_team: str
    comp: bool
    comp_seq: int
    pick_number: int | None
    tie_broken_by: str | None


@dataclass(frozen=True)
class DraftOrder:
    draft_year: int
    picks: list[OrderedPick]
    final: bool


@dataclass(frozen=True)
class OwnedPick:
    round: int
    original_team: str
    comp_seq: int
    owner_team: str
    pick_number: int | None


@dataclass(frozen=True)
class RoundOneSlot:
    team: str
    segment: int
    pct: Fraction
    tie_broken_by: str | None


type Metric = Callable[[str, list[str]], Fraction | None]


def _segments(
    games: Sequence[GameResult], season: int, teams: Sequence[str], now: datetime
) -> tuple[dict[str, int], bool]:
    """Each club's place among the playoff exits, and whether the order is final."""
    segments = dict.fromkeys(teams, NOT_IN_PLAYOFFS)
    regular = [g for g in games if g.season == season and g.game_type == "REG"]
    playoffs = [g for g in games if g.season == season and g.game_type in PLAYOFF_ROUNDS]
    if not regular or not all(g.played_by(now) for g in regular) or not playoffs:
        return segments, False
    final = False
    for game in sorted(playoffs, key=lambda g: PLAYOFF_ROUNDS.index(g.game_type)):
        stage = PLAYOFF_ROUNDS.index(game.game_type) + 1
        if not game.played_by(now):
            for team in (game.home, game.away):
                segments[team] = max(segments[team], stage)
            continue
        loser, winner = sorted((game.home, game.away), key=game.points_for)
        segments[loser] = stage
        segments[winner] = SUPER_BOWL_WINNER if game.game_type == PLAYOFF_ROUNDS[-1] else stage + 1
        final = final or game.game_type == PLAYOFF_ROUNDS[-1]
    return segments, final


class _TieBreak:
    def __init__(self, records: dict[str, TeamRecord]) -> None:
        self._records = records

    def _record(self, team: str) -> TeamRecord:
        return self._records.get(team) or TeamRecord(team, (), ())

    def sos(self, team: str, _: list[str]) -> Fraction | None:
        return strength_of_schedule(self._records, team) if team in self._records else Fraction(0)

    def head_to_head(self, team: str, group: list[str]) -> Fraction | None:
        others = frozenset(group) - {team}
        return self._record(team).pct_where(lambda opponent: opponent in others)

    def division(self, team: str, _: list[str]) -> Fraction | None:
        return self._record(team).division_pct

    def conference(self, team: str, _: list[str]) -> Fraction | None:
        return self._record(team).conference_pct

    def _common(self, team: str, group: list[str], minimum: int) -> Fraction | None:
        common = frozenset.intersection(*(self._record(t).opponents_played for t in group)) - frozenset(group)
        if any(self._record(t).games_against(common) < minimum for t in group):
            return None
        return self._record(team).pct_where(lambda opponent: opponent in common)

    def common_games(self, team: str, group: list[str]) -> Fraction | None:
        return self._common(team, group, 1)

    def common_games_four(self, team: str, group: list[str]) -> Fraction | None:
        return self._common(team, group, MIN_COMMON_GAMES)

    def victory(self, team: str, _: list[str]) -> Fraction | None:
        return strength_of_victory(self._records, team) if team in self._records else Fraction(0)

    def steps(self, group: list[str]) -> list[tuple[str, Metric]]:
        sos: list[tuple[str, Metric]] = [("strength_of_schedule", self.sos)]
        if len({DIVISION_OF[team] for team in group}) == 1:
            return [
                *sos,
                ("head_to_head", self.head_to_head),
                ("division_record", self.division),
                ("common_games", self.common_games),
                ("conference_record", self.conference),
            ]
        if len({conference_of(team) for team in group}) == 1:
            return [
                *sos,
                ("head_to_head", self.head_to_head),
                ("conference_record", self.conference),
                ("common_games", self.common_games_four),
            ]
        return [*sos, ("common_games", self.common_games_four), ("strength_of_victory", self.victory)]

    def first_pick(self, group: list[str]) -> tuple[str, str]:
        """The club of `group` (level on record) that picks first, and the step that decided it."""
        for name, metric in self.steps(group):
            values = {team: metric(team, group) for team in group}
            known = {team: value for team, value in values.items() if value is not None}
            if len(known) != len(group):
                continue
            lowest = min(known.values())
            worst = sorted(team for team, value in known.items() if value == lowest)
            if len(worst) == 1:
                return worst[0], name
            if len(worst) < len(group):
                return self.first_pick(worst)
        return min(group), COIN

    def order(self, group: list[str]) -> list[tuple[str, str | None]]:
        if len(group) == 1:
            return [(group[0], None)]
        remaining = sorted(group)
        ordered: list[tuple[str, str | None]] = []
        rule: str | None = None
        while len(remaining) > 1:
            team, rule = self.first_pick(remaining)
            ordered.append((team, rule))
            remaining.remove(team)
        ordered.append((remaining[0], rule))
        return ordered


def round_one(
    games: Sequence[GameResult], season: int, now: datetime, teams: Sequence[str] = NFLVERSE_TEAM_CODES
) -> tuple[list[RoundOneSlot], bool]:
    records = team_records_from_games(games, season, now)
    segments, final = _segments(games, season, teams, now)

    def pct(team: str) -> Fraction:
        record = records.get(team)
        return Fraction(0) if record is None else record.pct()

    breaker = _TieBreak(records)
    slots: list[RoundOneSlot] = []
    keys = sorted({(segments[team], pct(team)) for team in teams})
    for segment, level in keys:
        group = [team for team in teams if segments[team] == segment and pct(team) == level]
        slots.extend(RoundOneSlot(team, segment, level, rule) for team, rule in breaker.order(group))
    return slots, final


def _rotated(slots: list[RoundOneSlot], round_: int) -> list[RoundOneSlot]:
    """Round `round_`'s order: each run of clubs level on segment and record turned `round_ - 1` places."""
    out: list[RoundOneSlot] = []
    start = 0
    while start < len(slots):
        end = start
        while end < len(slots) and (slots[end].segment, slots[end].pct) == (slots[start].segment, slots[start].pct):
            end += 1
        run = slots[start:end]
        turn = (round_ - 1) % len(run)
        out.extend(run[turn:] + run[:turn])
        start = end
    return out


def build_order(draft_year: int, slots: list[RoundOneSlot], final: bool, owned: Sequence[OwnedPick]) -> DraftOrder:
    """Every round's picks, owners attached; with no `owned` rows each club holds its own."""
    by_key = {(p.round, p.original_team, p.comp_seq): p for p in owned}
    picks: list[OrderedPick] = []
    for round_ in range(1, ROUNDS + 1):
        regular = [
            (slot.team, 0, slot.tie_broken_by, by_key.get((round_, slot.team, 0)))
            for slot in _rotated(slots, round_)
            if not by_key or (round_, slot.team, 0) in by_key
        ]
        comps = sorted(
            (p for p in owned if p.round == round_ and p.comp_seq > 0 and round_ >= FIRST_COMP_ROUND),
            key=lambda p: (p.pick_number is None, p.pick_number or 0, p.original_team, p.comp_seq),
        )
        entries = regular + [(p.original_team, p.comp_seq, None, p) for p in comps]
        for index, (team, comp_seq, rule, pick) in enumerate(entries, start=1):
            picks.append(
                OrderedPick(
                    overall=len(picks) + 1,
                    round=round_,
                    pick_in_round=index,
                    original_team=team,
                    owner_team=team if pick is None else pick.owner_team,
                    comp=comp_seq > 0,
                    comp_seq=comp_seq,
                    pick_number=None if pick is None else pick.pick_number,
                    tie_broken_by=rule,
                )
            )
    return DraftOrder(draft_year=draft_year, picks=picks, final=final)


def load_ownership(conn: Connection, draft_year: int) -> list[OwnedPick]:
    rows = conn.execute(select(NFL_PICK_OWNERSHIP).where(NFL_PICK_OWNERSHIP.c.pick_season == draft_year)).all()
    return [OwnedPick(r.round, r.original_team, r.comp_seq, r.owner_team, r.pick_number) for r in rows]


def draft_order(conn: Connection, draft_year: int, now: datetime) -> DraftOrder:
    """The draft's order from the stored games; fails (StaleDataError) when they are behind in season."""
    season = draft_year - 1
    games = load_games(conn, season)
    check_games_fresh(games, season, now)
    slots, final = round_one(games, season, now)
    return build_order(draft_year, slots, final, load_ownership(conn, draft_year))
