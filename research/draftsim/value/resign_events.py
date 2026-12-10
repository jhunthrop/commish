"""RE-SIGN EVENTS AND THEIR FEATURES (Lane 318, re-sign preregistration sections 2 and 3; Lane 320, round 2's 2).

An event is a non-practice contract that ran out or was replaced while the player was on it (`Expired`,
`Extended`, `Retired`), ending after a season `E` the season inputs cover. It is labeled re-signed when the
player has another non-practice deal with the same club signed by league year `E + 1`. The features are what
was known at the end of `E`. The same feature reads serve the pack's expiring players (`feature_row`). Round 2
adds his snap shares, starter flag and worth rank (`resign_reads`), the guarantee at signing, a first-round pick
and an exercised fifth-year option. Round 3 reads the starter flag over the last two seasons and adds the larger
of the two snap shares (`share_max`). Round 4 (Lane 326) adds whether the deal is a rookie deal, his draft round,
the seasons since his draft, the fifth-year option's status (`option_status`) and his worth over the position's
league starters' median (`worth_rel`), whether a rookie deal is read before its window season (`rookie_window`,
amendment A1), and one window event per rookie deal at its window season, a first-rounder's fourth and any other's
last (`labeled_events(..., round4=...)`): the training analog of a young player read before his club decides.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

import numpy as np
import pandas as pd

from research.draftsim.value.load import ContractView
from research.draftsim.value.resign_reads import SeasonRead, SeasonReads

EVENT_STATUSES: Final = frozenset({"Expired", "Extended", "Retired"})
PRACTICE: Final = "Practice"
ROOKIE_TYPES: Final = frozenset({"Drafted", "UDFA"})
DEAL_KINDS: Final = ("veteran", "r1", "r2", "r3_4", "r5_7", "undrafted")
# Overall picks that close rounds 1, 2 and 4 in a typical draft (comp picks included from round 3).
_ROUND_ENDS: Final = ((32, "r1"), (64, "r2"), (140, "r3_4"))
GROUP_OF: Final = MappingProxyType({
    "QB": "QB", "RB": "RB", "WR": "WR", "TE": "TE", "OT": "OL", "IOL": "OL", "EDGE": "DL", "IDL": "DL",
    "LB": "LB", "CB": "DB", "S": "DB", "K": "ST", "P": "ST", "LS": "ST",
})  # fmt: skip
GROUPS: Final = ("QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB", "ST")
TOP_51: Final = 51
SEASONS_PAST_END: Final = 3
UNKNOWN_AGE_AT_SIGNING: Final = 22.5
FIRST_ROUND_LAST: Final = 32
# A rookie deal still running in its fifth season had its fifth-year option exercised (the source folds it in).
OPTION_SEASON_OFFSET: Final = 4
# The option is decided in the spring of the deal's fourth league year (round 4 preregistration 3.4).
OPTION_DECISION_OFFSET: Final = 3
OPTION_LEVELS: Final = ("not_eligible", "exercised", "undecided", "declined")
EXTENDED: Final = "Extended"
RETIRED: Final = "Retired"
UNDRAFTED_ROUND: Final = 8
_NO_ROUNDS: Final[Mapping[str, int]] = MappingProxyType({})


def draft_rounds(draft_picks: pd.DataFrame) -> dict[str, int]:
    """Each drafted player's round, from the draft picks (`player_id`, `round`)."""
    picks = draft_picks.dropna(subset=["player_id"])
    return {str(p): int(r) for p, r in zip(picks["player_id"], picks["round"], strict=True)}


def contract_end(contract: ContractView) -> int:
    """The last season of the first unbroken run of non-void year lines (`year_signed + years - 1` without lines)."""
    real = sorted(s for s, line in contract.lines.items() if not line.void)
    if not real:
        return contract.year_signed + max(contract.years, 1) - 1
    end = real[0]
    for season in real[1:]:
        if season != end + 1:
            break
        end = season
    return end


def club_at(contract: ContractView, season: int) -> str:
    line = contract.lines.get(season)
    return line.team if line is not None else contract.team


def deal_kind(contract: ContractView) -> str:
    if contract.contract_type == "UDFA":
        return "undrafted"
    if contract.contract_type != "Drafted":
        return "veteran"
    if contract.draft_overall is None:
        return "r5_7"
    return next((kind for last, kind in _ROUND_ENDS if contract.draft_overall <= last), "r5_7")


def cap_of(caps: Mapping[int, float], year: int) -> float:
    """The cap of `year`, or of the nearest year known (2010 had none)."""
    if year in caps:
        return caps[year]
    return caps[min(caps, key=lambda known: (abs(known - year), known))]


class ClubBooks:
    """Every non-practice year line by club and season, every player's seasons by club, the first-round picks,
    each player's draft round (`rounds`, round 4) and the season he entered the league."""

    def __init__(self, contracts: Sequence[ContractView], rounds: Mapping[str, int] = _NO_ROUNDS) -> None:
        self.first_round: frozenset[str] = frozenset(
            c.key for c in contracts if c.draft_overall is not None and c.draft_overall <= FIRST_ROUND_LAST
        )
        self.rounds = rounds
        self.entered: dict[str, int] = {}
        for contract in contracts:
            if contract.contract_type == PRACTICE:
                continue
            start = contract.draft_year if contract.draft_year is not None else contract.year_signed
            self.entered[contract.key] = min(self.entered.get(contract.key, start), start)
        self._lines: dict[tuple[str, int], list[tuple[int, float]]] = defaultdict(list)
        self._seasons: dict[tuple[str, str], set[int]] = defaultdict(set)
        for contract in contracts:
            if contract.contract_type == PRACTICE:
                continue
            for season, line in contract.lines.items():
                self._lines[line.team, season].append((contract.year_signed, line.cap_number))
                if not line.void:
                    self._seasons[contract.key, line.team].add(season)

    def space_share(self, team: str, season: int, signed_by: int, cap: float) -> float:
        """One minus the club's top 51 cap numbers of `season` among deals signed by `signed_by`, over `cap`."""
        numbers = sorted((n for signed, n in self._lines[team, season] if signed <= signed_by), reverse=True)
        return 1.0 - sum(numbers[:TOP_51]) / cap

    def draft_round(self, player: str) -> int:
        return self.rounds.get(player, UNDRAFTED_ROUND)

    def seasons_since_draft(self, player: str, season: int) -> int:
        return season - self.entered.get(player, season)

    def tenure(self, player: str, team: str, season: int) -> int:
        held = self._seasons[player, team]
        count = 0
        while season - count in held:
            count += 1
        return max(count, 1)


@dataclass(frozen=True)
class PlayerSeasons:
    """`V` by player and season and one age reading per player (age moves one a season)."""

    v: Mapping[tuple[str, int], float]
    age_at: Mapping[str, tuple[int, float]]

    @staticmethod
    def of(values: pd.DataFrame) -> "PlayerSeasons":
        v = {
            (str(p), int(s)): float(x)
            for p, s, x in zip(values["player_id"], values["season"], values["V"], strict=True)
        }
        latest = values.sort_values("season").groupby("player_id").tail(1)
        ages = {
            str(p): (int(s), float(a))
            for p, s, a in zip(latest["player_id"], latest["season"], latest["age"], strict=True)
        }
        return PlayerSeasons(v, ages)

    def age(self, player: str, season: int, signed: int) -> float:
        known = self.age_at.get(player)
        if known is None:
            return UNKNOWN_AGE_AT_SIGNING + (season - signed)
        return known[1] + (season - known[0])


@dataclass(frozen=True)
class Expiry:
    """A deal ending after season `end`, with his position, worth `v` in that season, age then and his season
    reads (round 2). `known_by` is the last season whose spring the read knows (round 4's option status): `end`
    when None."""

    contract: ContractView
    position: str
    end: int
    v: float
    age: float
    read: SeasonRead
    known_by: int | None = None


def option_exercised(contract: ContractView, end: int) -> bool:
    """A first-round rookie deal still running in its fifth season."""
    first_round = contract.draft_overall is not None and contract.draft_overall <= FIRST_ROUND_LAST
    return contract.contract_type == "Drafted" and first_round and end >= contract.year_signed + OPTION_SEASON_OFFSET


def first_round_rookie(contract: ContractView) -> bool:
    first_round = contract.draft_overall is not None and contract.draft_overall <= FIRST_ROUND_LAST
    return contract.contract_type == "Drafted" and first_round


def window_season(contract: ContractView) -> int:
    """Amendment A1.1: a first-round deal's fourth season, any other rookie deal's nominal last season."""
    if first_round_rookie(contract):
        return contract.year_signed + OPTION_DECISION_OFFSET
    return contract.year_signed + max(contract.years, 1) - 1


def rookie_window(contract: ContractView, known_by: int) -> bool:
    """Amendment A1.2: a rookie deal read before its window season."""
    return contract.contract_type in ROOKIE_TYPES and known_by < window_season(contract)


def option_status(contract: ContractView, end: int, known_by: int) -> str:
    """Round 4 preregistration 3.4: not eligible, not yet decided as of `known_by`, exercised, or declined."""
    if not first_round_rookie(contract):
        return "not_eligible"
    decided_in = contract.year_signed + OPTION_DECISION_OFFSET
    if known_by < decided_in:
        return "undecided"
    if end >= contract.year_signed + OPTION_SEASON_OFFSET or (end == decided_in and contract.status == EXTENDED):
        return "exercised"
    return "declined"


def feature_row(expiry: Expiry, books: ClubBooks, caps: Mapping[int, float], signed_by: int) -> dict[str, Any]:
    """His features, the club's space counted from its deals signed by `signed_by`."""
    contract, position, end = expiry.contract, expiry.position, expiry.end
    team = club_at(contract, end)
    known_by = end if expiry.known_by is None else expiry.known_by
    return {
        "player_id": contract.key, "team": team, "position": position, "group": GROUP_OF[position],
        "kind": deal_kind(contract), "season": end, "age": expiry.age, "v": expiry.v,
        "apy_share": contract.apy / cap_of(caps, contract.year_signed),
        "space_share": books.space_share(team, end + 1, signed_by, cap_of(caps, end + 1)),
        "tenure": books.tenure(contract.key, team, end),
        "share": expiry.read.share, "share_prev": expiry.read.share_prev, "share_max": expiry.read.share_max,
        "starter": float(expiry.read.starter),
        "rank": expiry.read.rank, "guarantee_share": contract.guaranteed / cap_of(caps, contract.year_signed),
        "first_round": float(contract.key in books.first_round), "option": float(option_exercised(contract, end)),
        "rookie_deal": float(contract.contract_type in ROOKIE_TYPES), "draft_round": books.draft_round(contract.key),
        "seasons_since_draft": books.seasons_since_draft(contract.key, end),
        "option_status": option_status(contract, end, known_by),
        "rookie_window": float(rookie_window(contract, known_by)), "worth_rel": expiry.read.worth_rel, "window": 0.0,
    }  # fmt: skip


def _next_deal(contract: ContractView, later: Sequence[ContractView], end: int) -> ContractView | None:
    """His deal with the same club signed after this one and by league year `end + 1`, if any."""
    team = club_at(contract, end)
    for other in later:
        if contract.year_signed < other.year_signed <= end + 1 and other.team == team:
            return other
    return None


def _held_after_window(contract: ContractView, later: Sequence[ContractView], season: int) -> bool:
    """He is with his club (its last line by `season`) in `season + 1`: on this deal or on another deal with it
    signed by league year `season + 1` (amendment A1.1)."""
    end = contract_end(contract)
    team = club_at(contract, min(end, season))
    if end > season and club_at(contract, season + 1) == team:
        return True
    return any(contract.year_signed < o.year_signed <= season + 1 and o.team == team for o in later)


@dataclass(frozen=True)
class Round4Events:
    """What round 4's events add (preregistration 2 and 3): each player's draft round, and the option-window
    events."""

    rounds: Mapping[str, int]


@dataclass(frozen=True)
class _EventReads:
    books: ClubBooks
    played: PlayerSeasons
    reads: SeasonReads
    caps: Mapping[int, float]

    def expiry(self, contract: ContractView, position: str, season: int, known_by: int | None = None) -> Expiry:
        player = str(contract.player_id)
        v = self.played.v.get((player, season), 0.0)
        age = self.played.age(player, season, contract.year_signed)
        return Expiry(contract, position, season, v, age, self.reads.read(player, position, season), known_by)


def _outcome_known(contract: ContractView, later: Sequence[ContractView], season: int, *, held: bool) -> bool:
    """Amendment A2.2: held or re-signed, on any other deal signed by league year `season + 1`, or retired."""
    moved = any(o is not contract and contract.year_signed < o.year_signed <= season + 1 for o in later)
    return held or moved or contract.status == RETIRED


def _ordinary_row(
    contract: ContractView, position: str, deals: Sequence[ContractView], ctx: _EventReads
) -> dict[str, Any]:
    end = contract_end(contract)
    row = feature_row(ctx.expiry(contract, position, end), ctx.books, ctx.caps, end)
    following = _next_deal(contract, deals, end)
    share = following.apy / cap_of(ctx.caps, following.year_signed) if following is not None else np.nan
    known = _outcome_known(contract, deals, end, held=following is not None)
    return {**row, "resigned": int(following is not None), "next_apy_share": share, "outcome_known": known}


def _window_row(
    contract: ContractView, position: str, deals: Sequence[ContractView], ctx: _EventReads
) -> dict[str, Any]:
    """Round 4's window event (amendment A1.1): read at the window season, known a season before it, labeled held."""
    season = window_season(contract)
    row = feature_row(ctx.expiry(contract, position, season, known_by=season - 1), ctx.books, ctx.caps, season)
    held = _held_after_window(contract, deals, season)
    known = _outcome_known(contract, deals, season, held=held)
    return {**row, "window": 1.0, "resigned": int(held), "next_apy_share": np.nan, "outcome_known": known}


def _in_window(contract: ContractView, wanted: set[int]) -> bool:
    season = window_season(contract)
    return contract.contract_type in ROOKIE_TYPES and season in wanted and contract_end(contract) >= season - 1


def _deals_by_player(contracts: Sequence[ContractView]) -> dict[str, list[ContractView]]:
    by_player: dict[str, list[ContractView]] = defaultdict(list)
    for contract in contracts:
        if contract.player_id is not None and contract.contract_type != PRACTICE:
            by_player[contract.player_id].append(contract)
    for deals in by_player.values():
        deals.sort(key=lambda c: (c.year_signed, c.contract_id))
    return by_player


def labeled_events(
    contracts: Sequence[ContractView],
    values: pd.DataFrame,
    caps: Mapping[int, float],
    ends: Iterable[int],
    round4: Round4Events | None = None,
) -> pd.DataFrame:
    """One row per event ending in `ends`, with its features, `resigned` and `next_apy_share`; with `round4`, the
    draft rounds it carries and its option-window events (`window` 1, no new deal's cost)."""
    wanted = set(ends)
    rounds = round4.rounds if round4 is not None else _NO_ROUNDS
    ctx = _EventReads(ClubBooks(contracts, rounds), PlayerSeasons.of(values), SeasonReads.of(values), caps)
    positions = {str(p): str(pos) for p, pos in zip(values["player_id"], values["pos"], strict=True)}
    rows: list[dict[str, Any]] = []
    for player, deals in _deals_by_player(contracts).items():
        for contract in deals:
            position = contract.position or positions.get(player)
            if position is None:
                continue
            if contract.status in EVENT_STATUSES and contract_end(contract) in wanted:
                rows.append(_ordinary_row(contract, position, deals, ctx))
            if round4 is not None and _in_window(contract, wanted):
                rows.append(_window_row(contract, position, deals, ctx))
    return pd.DataFrame(rows).sort_values(["season", "player_id"]).reset_index(drop=True) if rows else pd.DataFrame()


def held_after(seasons: Sequence[int], covered: Sequence[bool], end: int, p: float) -> tuple[float, ...]:
    """The share of each season's worth the club holds: 1 under contract, `p` in the three seasons after `end`."""
    return tuple(
        1.0 if is_covered else (p if end < season <= end + SEASONS_PAST_END else 0.0)
        for season, is_covered in zip(seasons, covered, strict=True)
    )
