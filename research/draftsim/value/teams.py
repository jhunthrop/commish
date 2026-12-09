"""NEEDS, WINDOWS, SEASON WEIGHTS AND THE CAP LEDGER per team (preregistration 1.7, contracts §1 `teams`)."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import median
from types import MappingProxyType
from typing import Final, Literal

from research.draftsim.value.teams_codes import POSITIONS, STARTERS

Window = Literal["contend", "middle", "rebuild"]

NEED_SEASON_WEIGHTS: Final = (0.5, 0.3, 0.2)
DEPTH_WEIGHT: Final = 0.25
NEED_EXPONENT: Final = 0.5
NEED_FLOOR: Final = 0.6
NEED_CEILING: Final = 1.6
WINDOW_BAND: Final = 10
TOP_51: Final = 51
WINDOW_WEIGHTS: Final[Mapping[Window, tuple[float, ...]]] = MappingProxyType({
    "contend": (1.0, 0.85, 0.7, 0.6, 0.5),
    "middle": (1.0, 0.9, 0.8, 0.7, 0.6),
    "rebuild": (0.8, 1.0, 1.0, 0.9, 0.8),
})  # fmt: skip


@dataclass(frozen=True)
class RosterPlayer:
    """A rostered player as the team pieces read him: worth only in seasons his contract covers."""

    player_id: str
    team: str
    position: str
    worth_by_season: tuple[float, ...]
    covered: tuple[bool, ...]

    def held_worth(self, index: int) -> float:
        return self.worth_by_season[index] if self.covered[index] else 0.0


def position_values(players: Sequence[RosterPlayer], team: str) -> dict[str, float]:
    """Each position's starters plus a quarter of the next man, over three seasons weighted."""
    out: dict[str, float] = {}
    for pos in POSITIONS:
        group = [p for p in players if p.team == team and p.position == pos]
        total = 0.0
        for index, weight in enumerate(NEED_SEASON_WEIGHTS):
            held = sorted((p.held_worth(index) for p in group), reverse=True)
            starters = STARTERS[pos]
            depth = held[starters] if len(held) > starters else 0.0
            total += weight * (sum(held[:starters]) + DEPTH_WEIGHT * depth)
        out[pos] = total
    return out


def needs(players: Sequence[RosterPlayer], teams: Sequence[str]) -> dict[str, dict[str, float]]:
    values = {team: position_values(players, team) for team in teams}
    out: dict[str, dict[str, float]] = {}
    for team in teams:
        out[team] = {}
        for pos in POSITIONS:
            typical = median(values[other][pos] for other in teams)
            own = values[team][pos]
            raw = NEED_CEILING if own <= 0 else (typical / own) ** NEED_EXPONENT
            out[team][pos] = round(min(NEED_CEILING, max(NEED_FLOOR, raw)), 3)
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
    lines: Sequence[CapLine], teams: Sequence[str], seasons: Sequence[int], caps: Sequence[float]
) -> dict[str, list[dict[str, int]]]:
    """Per team and season: the top 51 cap numbers of live contracts, dead money, and the space left."""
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
                              "space": round(cap - committed - dead_money)})  # fmt: skip
    return out
