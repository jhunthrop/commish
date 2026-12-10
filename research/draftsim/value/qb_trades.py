"""THE VETERAN TRADES THE POSITION PREMIUM IS MEASURED ON (Lane 328, preregistration part A; Lane 332,
docs/research/2026-12-10-nfl-draft-contract-worth-preregistration.md section 3).

Every trade in the store dated 2016 through 2025 between two clubs in which a player on a veteran contract
(preregistration 1.5, `build.is_veteran`) moved and the club receiving him gave at least one first- or
second-round pick of the current or a later draft. The trade's position is that of the veteran the receiving
club took with the largest APY; Lane 328's quarterback list is the trades in which it took a veteran
quarterback. Conditional assets count as the store records them. A pick the store records as the
player drafted with it (a draft held after the trade date) is read back as that pick: its season, round and
overall number, the club that gave it as its original club.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Any, Final

from sqlalchemy import Connection, text

from research.draftsim.prospects import DRAFT_FIRST_DAYS
from research.draftsim.value.build import first_seasons, is_veteran, rostered
from research.draftsim.value.load import ContractView, load_inputs
from research.draftsim.value.onfield import onfield_values
from research.draftsim.value.teams_codes import current_team_code

FIRST_DAY: Final = date(2016, 1, 1)
LAST_DAY: Final = date(2025, 12, 31)
TOP_ROUNDS: Final = frozenset({1, 2})
QB: Final = "QB"
TWO_CLUBS: Final = 2


@dataclass(frozen=True)
class TradeItem:
    """One asset of a trade as of its date: a player (`player_id`) or a pick (season, round, number)."""

    gave: str
    received: str
    label: str
    conditional: bool
    player_id: str | None = None
    pick_season: int | None = None
    pick_round: int | None = None
    pick_number: int | None = None
    original_team: str | None = None
    spent: bool = False  # a pick the store records as the player drafted with it

    @property
    def is_pick(self) -> bool:
        return self.player_id is None or self.spent


@dataclass(frozen=True)
class VeteranTrade:
    trade_id: int
    trade_date: date
    receiver: str
    sender: str
    position: str  # the position of the veteran the receiver took with the largest APY
    veterans: tuple[str, ...]  # the veterans the receiver took, by name
    positions: frozenset[str]  # every position among them
    items: tuple[TradeItem, ...]

    @property
    def moment(self) -> datetime:
        """The pack day: the start of the trade's date."""
        return datetime.combine(self.trade_date, time(), tzinfo=UTC)

    def payload(self) -> dict[str, Any]:
        return {"trade_id": self.trade_id, "date": self.trade_date.isoformat(), "receiver": self.receiver,
                "sender": self.sender, "position": self.position, "veterans": list(self.veterans),
                "assets": [describe(i) for i in self.items]}  # fmt: skip


def describe(item: TradeItem) -> str:
    """`DEN to SEA: 2023 round 1 No. 5` or `DEN to SEA: Noah Fant`; spent and conditional marked."""
    if item.is_pick:
        number = f" No. {item.pick_number}" if item.pick_number else f" ({item.original_team})"
        what = f"{item.pick_season} round {item.pick_round}{number}"
        if item.spent:
            what += f", spent on {item.label}"
    else:
        what = item.label
    return f"{item.gave} to {item.received}: {what}" + (" (conditional)" if item.conditional else "")


_ROWS: Final = text(
    "select t.trade_id, t.trade_date, t.gave, t.received, t.asset_kind, t.asset_key, t.pfr_id, t.player_name, "
    "t.pick_season, t.pick_round, t.pick_number, t.conditional, p.id as gsis, d.season as drafted, "
    "d.round as drafted_round, d.pick as drafted_pick "
    "from research.nfl_trades t left join research.players p on p.pfr_id = t.pfr_id "
    "left join research.nfl_draft_picks d on d.player_id = p.id "
    "where t.trade_date between :first and :last and t.trade_id in "
    "(select trade_id from research.nfl_trades where asset_kind = 'player') order by t.trade_id, t.asset_key"
)


def _round(value: object) -> int | None:
    return int(value) if isinstance(value, int) or (isinstance(value, str) and value.isdigit()) else None


def _original_team(asset_key: str) -> str | None:
    parts = asset_key.split(":")
    if len(parts) == 4 and not parts[3].isdigit():  # noqa: PLR2004 - pick:<season>:<round>:<club or number>
        return current_team_code(parts[3])
    return None


def _item(row: Mapping[str, Any]) -> TradeItem:
    gave, received = current_team_code(row["gave"]), current_team_code(row["received"])
    conditional = bool(row["conditional"])
    if row["asset_kind"] == "pick":
        return TradeItem(gave, received, row["asset_key"], conditional, pick_season=row["pick_season"],
                         pick_round=_round(row["pick_round"]), pick_number=row["pick_number"],
                         original_team=_original_team(row["asset_key"]) or gave)  # fmt: skip
    label = str(row["player_name"] or row["pfr_id"])
    drafted = row["drafted"]
    if drafted is not None and drafted in DRAFT_FIRST_DAYS and row["trade_date"] < DRAFT_FIRST_DAYS[drafted]:
        return TradeItem(gave, received, label, conditional, player_id=row["gsis"], pick_season=int(drafted),
                         pick_round=int(row["drafted_round"]), pick_number=int(row["drafted_pick"]),
                         original_team=gave, spent=True)  # fmt: skip
    return TradeItem(gave, received, label, conditional, player_id=row["gsis"])


def read_trades(conn: Connection) -> dict[int, tuple[date, list[TradeItem]]]:
    """Every trade in the window with a player in it, its assets read as of its date."""
    out: dict[int, tuple[date, list[TradeItem]]] = {}
    for row in conn.execute(_ROWS, {"first": FIRST_DAY, "last": LAST_DAY}).mappings():
        out.setdefault(int(row["trade_id"]), (row["trade_date"], []))[1].append(_item(dict(row)))
    return out


@dataclass(frozen=True)
class _Taken:
    name: str
    position: str
    apy: float


def _veterans(
    items: Sequence[TradeItem], contracts: Mapping[str, ContractView], first: Mapping[str, int]
) -> dict[str, list[_Taken]]:
    """Receiving club to the veterans it took."""
    out: dict[str, list[_Taken]] = defaultdict(list)
    for item in items:
        if item.is_pick or item.player_id is None:
            continue
        contract = contracts.get(item.player_id)
        if contract is not None and contract.position is not None and is_veteran(contract, first):
            out[item.received].append(_Taken(item.label, contract.position, contract.apy))
    return out


def _gave_top_pick(items: Sequence[TradeItem], club: str, year: int) -> bool:
    return any(
        i.is_pick and i.gave == club and i.pick_round in TOP_ROUNDS and (i.pick_season or 0) >= year for i in items
    )


def select_trades(conn: Connection) -> list[VeteranTrade]:
    """Every receiving club's veteran trade of the window, in date order."""
    trades = read_trades(conn)
    by_year: dict[int, list[int]] = defaultdict(list)
    for trade_id, (day, _items) in trades.items():
        by_year[day.year].append(trade_id)
    selected: list[VeteranTrade] = []
    for year, ids in sorted(by_year.items()):
        inputs = load_inputs(conn, year, datetime(year, 12, 31, tzinfo=UTC))
        contracts = rostered(inputs.contracts, year, live=False)
        first = first_seasons(onfield_values(inputs.seasons))
        for trade_id in ids:
            day, items = trades[trade_id]
            clubs = {i.gave for i in items} | {i.received for i in items}
            for receiver, taken in _veterans(items, contracts, first).items():
                if len(clubs) == TWO_CLUBS and _gave_top_pick(items, receiver, year):
                    sender = next(iter(clubs - {receiver}))
                    lead = max(taken, key=lambda t: t.apy)
                    selected.append(VeteranTrade(
                        trade_id, day, receiver, sender, lead.position, tuple(t.name for t in taken),
                        frozenset(t.position for t in taken), tuple(items),
                    ))  # fmt: skip
    return sorted(selected, key=lambda t: (t.trade_date, t.trade_id))


def quarterback_trades(trades: Sequence[VeteranTrade]) -> list[VeteranTrade]:
    """Lane 328's list: the trades in which the receiving club took a veteran quarterback."""
    return [t for t in trades if QB in t.positions]
