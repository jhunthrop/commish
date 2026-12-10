"""THE PACK'S INPUTS AS OF ONE DAY, read from the store (Lane 311's tables and the season inputs).

`load_inputs(conn, draft_year, now)` reads everything a pack for `draft_year` needs as it could be
known at `now`: seasons through `draft_year - 1`, contracts signed through `draft_year`, trades dated
before `now`, games, drafts before `draft_year`. A contract the source lists under a pair of clubs goes to
the club the player's seasons put him with (`resolve_handed_on`, Lane 321). The same reader serves the live pack and the trade
gate's rebuilt packs of past drafts (preregistration 2.3).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Final

import pandas as pd
from sqlalchemy import Connection, text

from research.draftsim.value.gm import TradeAsset
from research.draftsim.value.onfield import load_player_seasons
from research.draftsim.value.teams_codes import current_team_code, pack_position

# The first draft the pieces read (the curve, the mix, the position preferences: preregistration 1.6, 1.8).
FIRST_DRAFT: Final = 2013
HANDED_ON: Final = "/"


@dataclass(frozen=True)
class ContractLine:
    season: int
    team: str
    cap_number: float
    base_salary: float
    prorated_bonus: float
    guaranteed_salary: float
    void: bool


@dataclass(frozen=True)
class ContractView:
    contract_id: str
    player_id: str | None
    otc_id: int
    name: str
    position: str | None
    team: str
    year_signed: int
    years: int
    apy: float
    draft_year: int | None
    active: bool
    lines: Mapping[int, ContractLine]
    contract_type: str | None = None
    status: str | None = None
    draft_overall: int | None = None
    guaranteed: float = 0.0  # guaranteed money at signing (Lane 320)
    handed_on: tuple[str, ...] = ()  # the clubs of a source pair (`LV/BAL`), in no fixed order (Lane 321)

    @property
    def key(self) -> str:
        return self.player_id or f"otc:{self.otc_id}"


def handed_on_clubs(source_team: str) -> tuple[str, ...]:
    """The clubs of a source pair (`LAR/CLE`) as today's codes; a single club is no pair."""
    parts = source_team.split(HANDED_ON)
    return tuple(current_team_code(part) for part in parts) if len(parts) > 1 else ()


def _club_by_season(seasons: pd.DataFrame) -> dict[tuple[str, int], frozenset[str]]:
    clubs: dict[tuple[str, int], set[str]] = {}
    for player, season, team in zip(seasons["player_id"], seasons["season"], seasons["team"], strict=True):
        clubs.setdefault((str(player), int(season)), set()).add(current_team_code(str(team)))
    return {key: frozenset(teams) for key, teams in clubs.items()}


def _held_by(contract: ContractView, clubs: Mapping[tuple[str, int], frozenset[str]]) -> str:
    """The pair's one club he played for in the latest season of the deal he played for either; else the source's."""
    for season in range(contract.year_signed + max(contract.years, 1) - 1, contract.year_signed - 1, -1):
        played = clubs.get((contract.key, season), frozenset()) & set(contract.handed_on)
        if played:
            return next(iter(played)) if len(played) == 1 else contract.team
    return contract.team


def resolve_handed_on(contracts: Sequence[ContractView], seasons: pd.DataFrame) -> tuple[ContractView, ...]:
    """Each pair contract on the club the player's seasons put him with (the source's pair has no order)."""
    clubs = _club_by_season(seasons)
    return tuple(replace(c, team=_held_by(c, clubs)) if c.handed_on else c for c in contracts)


@dataclass(frozen=True)
class PackInputs:
    draft_year: int
    now: datetime
    seasons: pd.DataFrame
    draft_picks: pd.DataFrame
    games: pd.DataFrame
    caps_known: Mapping[int, float]
    contracts: tuple[ContractView, ...]
    rookie_scale: Mapping[int, tuple[float, float, float, float]]
    rookie_scale_year: int | None
    trades: tuple[TradeAsset, ...]
    pfr_to_gsis: Mapping[str, str]


def _frame(conn: Connection, sql: str, **params: Any) -> pd.DataFrame:
    result = conn.execute(text(sql), params)
    return pd.DataFrame(result.mappings().all(), columns=list(result.keys()))


def _f(value: object) -> float:
    return float(value) if value is not None else 0.0  # type: ignore[arg-type]


def _contracts(conn: Connection, draft_year: int) -> tuple[ContractView, ...]:
    lines: dict[str, dict[int, ContractLine]] = {}
    for row in conn.execute(
        text(
            "select y.contract_id, y.season, y.team, y.cap_number, y.base_salary, y.prorated_bonus, "
            "y.guaranteed_salary, y.is_void_year from research.nfl_contract_years y "
            "join research.nfl_contracts c using (contract_id) where c.year_signed <= :y"
        ),
        {"y": draft_year},
    ).mappings():
        lines.setdefault(row["contract_id"], {})[int(row["season"])] = ContractLine(
            int(row["season"]), current_team_code(row["team"]), _f(row["cap_number"]), _f(row["base_salary"]),
            _f(row["prorated_bonus"]), _f(row["guaranteed_salary"]), bool(row["is_void_year"]),
        )  # fmt: skip
    out: list[ContractView] = []
    for row in conn.execute(
        text(
            "select contract_id, player_id, otc_id, player_name, position, team, year_signed, years, apy, "
            "draft_year, is_active, contract_type, status, draft_overall, guaranteed, source_team "
            "from research.nfl_contracts where year_signed is not null and year_signed <= :y"
        ),
        {"y": draft_year},
    ).mappings():
        out.append(
            ContractView(
                row["contract_id"],
                row["player_id"],
                int(row["otc_id"]),
                row["player_name"],
                pack_position(row["position"]),
                current_team_code(row["team"]),
                int(row["year_signed"]),
                int(row["years"]),
                _f(row["apy"]),
                row["draft_year"],
                bool(row["is_active"]),
                lines.get(row["contract_id"], {}),
                row["contract_type"],
                row["status"],
                row["draft_overall"],
                _f(row["guaranteed"]),
                handed_on_clubs(row["source_team"]),
            )
        )
    return tuple(out)


def _rookie_scale(conn: Connection, draft_year: int) -> tuple[dict[int, tuple[float, float, float, float]], int | None]:
    year = conn.execute(
        text("select max(draft_year) from research.nfl_rookie_scale where draft_year <= :y"), {"y": draft_year}
    ).scalar()
    if year is None:
        return {}, None
    scale = {
        int(row["overall"]): (
            _f(row["year_one_cap"]),
            _f(row["year_two_cap"]),
            _f(row["year_three_cap"]),
            _f(row["year_four_cap"]),
        )
        for row in conn.execute(
            text("select * from research.nfl_rookie_scale where draft_year = :y"), {"y": year}
        ).mappings()
    }
    return scale, int(year)


def _trades(conn: Connection, now: datetime, since: date = date.min) -> tuple[TradeAsset, ...]:
    rows = conn.execute(
        text(
            "select trade_id, trade_date, season, gave, received, asset_kind, asset_key, pfr_id, pick_season, "
            "pick_round, pick_number from research.nfl_trades where trade_date >= :s and trade_date < :d "
            "and not conditional order by trade_date, trade_id"
        ),
        {"s": since, "d": now.date()},
    ).mappings()
    return tuple(
        TradeAsset(
            str(row["trade_id"]),
            row["trade_date"],
            int(row["season"]),
            current_team_code(row["gave"]),
            current_team_code(row["received"]),
            row["asset_kind"],
            row["pfr_id"],
            row["pick_season"],
            row["pick_round"],
            row["pick_number"],
            _original_team(row["asset_key"]),
        )
        for row in rows
    )


def _original_team(asset_key: str) -> str | None:
    """`pick:<season>:<round>:<number or original team>`: the original team when the key names one."""
    parts = asset_key.split(":")
    if len(parts) == 4 and parts[0] == "pick" and not parts[3].isdigit():  # noqa: PLR2004 - the key's four parts
        return current_team_code(parts[3])
    return None


def _draft_picks(conn: Connection, before: int) -> pd.DataFrame:
    picks = _frame(
        conn,
        "select season, pick, round, player_id, position, team from research.nfl_draft_picks "
        "where season >= :first and season < :y",
        first=FIRST_DRAFT,
        y=before,
    )
    return picks.assign(team=picks["team"].map(current_team_code))


def draft_selections(conn: Connection, draft_year: int) -> dict[int, str]:
    """A past draft's picks as made: overall to the club that made it (the gate's current-year picks)."""
    rows = conn.execute(
        text("select pick, team from research.nfl_draft_picks where season = :y"), {"y": draft_year}
    ).all()
    return {int(pick): current_team_code(team) for pick, team in rows}


def load_inputs(conn: Connection, draft_year: int, now: datetime) -> PackInputs:
    caps = {int(s): float(c) for s, c in conn.execute(text("select season, cap from research.nfl_cap_league"))}
    scale, scale_year = _rookie_scale(conn, draft_year)
    seasons = load_player_seasons(conn, draft_year - 1)
    return PackInputs(
        draft_year=draft_year,
        now=now,
        seasons=seasons,
        draft_picks=_draft_picks(conn, draft_year),
        games=_frame(
            conn,
            "select season, home_team, away_team, home_score, away_score from research.nflverse_games "
            "where game_type = 'REG' and season < :y and gameday < :d",
            y=draft_year,
            d=now.date(),
        ),
        caps_known={s: c for s, c in caps.items() if s <= draft_year},
        contracts=resolve_handed_on(_contracts(conn, draft_year), seasons),
        rookie_scale=scale,
        rookie_scale_year=scale_year,
        trades=_trades(conn, now),
        pfr_to_gsis={pfr: gsis for gsis, pfr in conn.execute(text("select id, pfr_id from research.players")) if pfr},
    )


def trades_between(conn: Connection, first: date, last: date) -> tuple[TradeAsset, ...]:
    """Every unconditional trade asset dated `first` through `last` (the gate's draft window)."""
    return _trades(conn, datetime.combine(last + timedelta(days=1), time(), tzinfo=UTC), first)
