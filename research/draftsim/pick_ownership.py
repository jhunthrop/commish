"""WHO OWNS EACH PICK OF A DRAFT (Lane 311), from the trades and the rulings, into `nfl_pick_ownership`.

Every club starts with its own rounds 1 to 7. A forfeited pick is removed and a compensatory pick added
(`nfl_pick_rulings`). Then each pick trade dated on or before `now` moves its pick from the club that gave it
to the club that received it, in date order (trade id within a day), so a pick traded twice ends with the
last receiver and one traded back ends home, each trade listed in `via_trade_ids`.

Which pick a trade moved: a numbered pick held by the giver matches by number (a compensatory pick, a
numbered pick of a set order); otherwise the giver's own pick of that round when it still holds it, else the
earliest-acquired pick of that round it holds. The file never says which of two unnumbered picks of one round
a club gave, so a club holding its own and an acquired one is taken to give its own. A trade naming a round the file left unset (a conditional
pick) or a pick the giver does not hold cannot be placed: it is counted as unresolved and moves nothing.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Final

from sqlalchemy import Connection, delete, select

from research.db.schema import NFL_PICK_OWNERSHIP, NFL_PICK_RULINGS, NFL_TRADES
from research.pipeline.nflverse.franchises import NFLVERSE_TEAM_CODES
from research.pipeline.table_writes import insert_rows

ROUNDS: Final = 7
OWN_PICK: Final = 0
FORFEITED: Final = "forfeited"
COMPENSATORY: Final = "compensatory"


@dataclass(frozen=True)
class PickRuling:
    round: int
    team: str
    kind: str
    seq: int
    pick_number: int | None


@dataclass(frozen=True)
class PickMove:
    trade_id: int
    trade_date: date
    gave: str
    received: str
    round: int | None
    pick_number: int | None


@dataclass(frozen=True)
class PickOwnership:
    pick_season: int
    round: int
    original_team: str
    comp_seq: int
    owner_team: str
    pick_number: int | None
    via_trade_ids: tuple[str, ...] = field(default=())


@dataclass(frozen=True)
class OwnershipPass:
    picks: list[PickOwnership]
    unresolved: int


type PickKey = tuple[int, str, int]


def _starting_picks(
    pick_season: int, teams: Sequence[str], rulings: Iterable[PickRuling]
) -> dict[PickKey, PickOwnership]:
    picks = {
        (round_, team, OWN_PICK): PickOwnership(pick_season, round_, team, OWN_PICK, team, None)
        for team in teams
        for round_ in range(1, ROUNDS + 1)
    }
    for ruling in rulings:
        if ruling.kind == FORFEITED:
            picks.pop((ruling.round, ruling.team, OWN_PICK), None)
        elif ruling.kind == COMPENSATORY:
            key = (ruling.round, ruling.team, ruling.seq)
            picks[key] = PickOwnership(
                pick_season, ruling.round, ruling.team, ruling.seq, ruling.team, ruling.pick_number
            )
    return picks


def _which(picks: dict[PickKey, PickOwnership], move: PickMove, acquired_at: dict[PickKey, int]) -> PickKey | None:
    held = [key for key, pick in picks.items() if pick.owner_team == move.gave and key[0] == move.round]
    if move.pick_number is not None:
        numbered = [key for key in held if picks[key].pick_number == move.pick_number]
        if numbered:
            return numbered[0]
    own = (move.round, move.gave, OWN_PICK) if move.round is not None else None
    if own in held:
        return own
    acquired = sorted(held, key=lambda key: (acquired_at.get(key, -1), key))
    return acquired[0] if acquired else None


def resolve_ownership(
    pick_season: int, teams: Sequence[str], rulings: Iterable[PickRuling], moves: Iterable[PickMove], now: datetime
) -> OwnershipPass:
    picks = _starting_picks(pick_season, teams, rulings)
    acquired_at: dict[PickKey, int] = {}
    unresolved = 0
    ordered = sorted((m for m in moves if m.trade_date <= now.date()), key=lambda m: (m.trade_date, m.trade_id))
    for order, move in enumerate(ordered):
        key = None if move.round is None else _which(picks, move, acquired_at)
        if key is None:
            unresolved += 1
            continue
        pick = picks[key]
        picks[key] = replace(
            pick,
            owner_team=move.received,
            pick_number=pick.pick_number if move.pick_number is None else move.pick_number,
            via_trade_ids=(*pick.via_trade_ids, str(move.trade_id)),
        )
        acquired_at[key] = order
    return OwnershipPass(picks=[picks[key] for key in sorted(picks)], unresolved=unresolved)


def _rulings(conn: Connection, pick_season: int) -> list[PickRuling]:
    rows = conn.execute(select(NFL_PICK_RULINGS).where(NFL_PICK_RULINGS.c.season == pick_season)).all()
    return [PickRuling(r.round, r.team, r.kind, r.seq, r.pick_number) for r in rows]


def _moves(conn: Connection, pick_season: int) -> list[PickMove]:
    rows = conn.execute(
        select(NFL_TRADES).where(NFL_TRADES.c.asset_kind == "pick", NFL_TRADES.c.pick_season == pick_season)
    ).all()
    return [PickMove(r.trade_id, r.trade_date, r.gave, r.received, r.pick_round, r.pick_number) for r in rows]


def compute_ownership(conn: Connection, pick_season: int, now: datetime) -> OwnershipPass:
    """Recomputes and rewrites one draft's ownership as of `now`."""
    result = resolve_ownership(
        pick_season, NFLVERSE_TEAM_CODES, _rulings(conn, pick_season), _moves(conn, pick_season), now
    )
    conn.execute(delete(NFL_PICK_OWNERSHIP).where(NFL_PICK_OWNERSHIP.c.pick_season == pick_season))
    insert_rows(
        conn,
        NFL_PICK_OWNERSHIP,
        [{**vars(pick), "via_trade_ids": list(pick.via_trade_ids), "computed_at": now} for pick in result.picks],
    )
    return result
