"""NEEDS, WINDOWS, SEASON WEIGHTS AND THE CAP LEDGER per team (preregistration 1.7, contracts §1 `teams`).

Lane 318: a club holds a player's worth in full under contract and in part (his re-sign probability) in the
three seasons after it ends; a position's value weights its starters and three backups by their slot's snap
share (`depth.fit_depth`); the ledger carries the expected cost of re-signing beside the space.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import median
from types import MappingProxyType
from typing import Final, Literal

from research.draftsim.value.teams_codes import POSITIONS

Window = Literal["contend", "middle", "rebuild"]

NEED_SEASON_WEIGHTS: Final = (0.5, 0.3, 0.2)
NEED_EXPONENT: Final = 0.5
NEED_FLOOR: Final = 0.6
NEED_CEILING: Final = 1.6
# Lane 320, a ruling: clubs find kickers, punters and long snappers mostly outside the draft, so a specialist's
# need never lifts above neutral, and a club with an established one sits below it.
SPECIALISTS: Final = frozenset({"K", "P", "LS"})
SPECIALIST_NEED_FLOOR: Final = 0.7
SPECIALIST_NEED_CEILING: Final = 1.0
WINDOW_BAND: Final = 10
TOP_51: Final = 51
WINDOW_WEIGHTS: Final[Mapping[Window, tuple[float, ...]]] = MappingProxyType({
    "contend": (1.0, 0.85, 0.7, 0.6, 0.5),
    "middle": (1.0, 0.9, 0.8, 0.7, 0.6),
    "rebuild": (0.8, 1.0, 1.0, 0.9, 0.8),
})  # fmt: skip


@dataclass(frozen=True)
class RosterPlayer:
    """A player as the team pieces read him: `held` is the share of each season's worth his club holds (1 under
    contract, his re-sign probability in the seasons after it, 0 otherwise)."""

    player_id: str
    team: str
    position: str
    worth_by_season: tuple[float, ...]
    held: tuple[float, ...]

    def held_worth(self, index: int) -> float:
        return self.worth_by_season[index] * self.held[index]


def position_values(
    players: Sequence[RosterPlayer], team: str, depth: Mapping[str, Sequence[float]]
) -> dict[str, float]:
    """Each position's held worth, best first, weighted by its depth slots, over three seasons weighted."""
    out: dict[str, float] = {}
    for pos in POSITIONS:
        group = [p for p in players if p.team == team and p.position == pos]
        total = 0.0
        for index, weight in enumerate(NEED_SEASON_WEIGHTS):
            held = sorted((p.held_worth(index) for p in group), reverse=True)
            total += weight * sum(slot * worth for slot, worth in zip(depth[pos], held, strict=False))
        out[pos] = total
    return out


def need_bounds(position: str) -> tuple[float, float]:
    if position in SPECIALISTS:
        return SPECIALIST_NEED_FLOOR, SPECIALIST_NEED_CEILING
    return NEED_FLOOR, NEED_CEILING


def league_medians(
    players: Sequence[RosterPlayer], teams: Sequence[str], depth: Mapping[str, Sequence[float]]
) -> dict[str, float]:
    """Each position's median held worth across the clubs, the typical club a need is read against. The pack
    carries it (`teams_median_by_position`, Lane 324) so the engine reads need live as picks and trades move
    players."""
    values = {team: position_values(players, team, depth) for team in teams}
    return {pos: median(values[team][pos] for team in teams) for pos in POSITIONS}


def need_of(position: str, own: float, typical: float) -> float:
    """(typical / own) ^ 0.5 inside the position's bounds, the ceiling when the club holds nothing there."""
    floor, ceiling = need_bounds(position)
    raw = ceiling if own <= 0 else (typical / own) ** NEED_EXPONENT
    return round(min(ceiling, max(floor, raw)), 3)


def needs(
    players: Sequence[RosterPlayer], teams: Sequence[str], depth: Mapping[str, Sequence[float]]
) -> dict[str, dict[str, float]]:
    typical = league_medians(players, teams, depth)
    out: dict[str, dict[str, float]] = {}
    for team in teams:
        own = position_values(players, team, depth)
        out[team] = {pos: need_of(pos, own[pos], typical[pos]) for pos in POSITIONS}
    return out


def roster_worth(players: Sequence[RosterPlayer], teams: Sequence[str], index: int = 0) -> dict[str, float]:
    totals = dict.fromkeys(teams, 0.0)
    for player in players:
        if player.team in totals:
            totals[player.team] += player.held_worth(index)
    return totals


def windows(worth: Mapping[str, float]) -> dict[str, Window]:
    ordered = sorted(worth, key=lambda team: (-worth[team], team))
    out: dict[str, Window] = {}
    for place, team in enumerate(ordered):
        if place < WINDOW_BAND:
            out[team] = "contend"
        elif place >= len(ordered) - WINDOW_BAND:
            out[team] = "rebuild"
        else:
            out[team] = "middle"
    return out


def season_weights(window: Window, caps: Sequence[float]) -> list[float]:
    """The window's weights times the cap deflator back to the league year (preregistration 1.1)."""
    league = caps[0]
    return [round(weight * league / cap, 4) for weight, cap in zip(WINDOW_WEIGHTS[window], caps, strict=True)]


@dataclass(frozen=True)
class CapLine:
    team: str
    season: int
    cap_number: float
    dead: bool


def cap_ledger(
    lines: Sequence[CapLine],
    teams: Sequence[str],
    seasons: Sequence[int],
    caps: Sequence[float],
    resigns: Mapping[tuple[str, int], float],
) -> dict[str, list[dict[str, int]]]:
    """Per team and season: the top 51 cap numbers of live contracts, dead money, the space left, and the
    expected cost of the re-signings (`resigns`, by team and season), which the space does not take off."""
    live: dict[tuple[str, int], list[float]] = defaultdict(list)
    dead: dict[tuple[str, int], float] = defaultdict(float)
    for line in lines:
        if line.dead:
            dead[line.team, line.season] += line.cap_number
        else:
            live[line.team, line.season].append(line.cap_number)
    out: dict[str, list[dict[str, int]]] = {}
    for team in teams:
        out[team] = []
        for season, cap in zip(seasons, caps, strict=True):
            committed = sum(sorted(live[team, season], reverse=True)[:TOP_51])
            dead_money = dead[team, season]
            out[team].append({"season": season, "committed_top51": round(committed), "dead": round(dead_money),
                              "space": round(cap - committed - dead_money),
                              "expected_resigns": round(resigns.get((team, season), 0.0))})  # fmt: skip
    return out
