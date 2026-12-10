"""THE VALUE PIECES OF ONE PACK: fits as of a day, then players, slots, picks and teams (spec 6).

`fit_values` fits everything a pack for `draft_year` reads from data that could be known then;
`build_core` turns the fits and the rostered contracts into the pack's value sections. The live pack
(`research.draftsim.pack`) and the trade gate's past packs (`trade_gate`) both come through here.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Final

import numpy as np
import pandas as pd

from research.draftsim.value.contract_worth import contract_worth
from research.draftsim.value.depth import DepthTable, depth_seasons, fit_depth
from research.draftsim.value.expiring import (
    Resign,
    ResignChoice,
    ResignFits,
    fit_resign,
    pending_contracts,
    read_resigns,
)
from research.draftsim.value.future_picks import (
    Persistence,
    fit_persistence,
    future_pick_surplus,
    strength_slots,
    win_percentages,
)
from research.draftsim.value.load import ContractLine, ContractView, PackInputs
from research.draftsim.value.money import POINT, DollarLine, PricedContract, fit_dollar_lines, project_caps
from research.draftsim.value.onfield import onfield_values
from research.draftsim.value.projection import RidgeFit, fit_positions, pairs, project_forward
from research.draftsim.value.prospects import (
    Curve,
    drafted_outcomes,
    fit_curve,
    position_mix,
    rookie_cap_by_season,
    slot_surplus,
)
from research.draftsim.value.resign_events import (
    FIRST_ROUND_LAST,
    ClubBooks,
    Expiry,
    club_at,
    contract_end,
    held_after,
)
from research.draftsim.value.resign_reads import SeasonReads, scaled_rank
from research.draftsim.value.teams import (
    CapLine,
    RosterPlayer,
    Window,
    cap_ledger,
    league_medians,
    needs,
    roster_worth,
    season_weights,
    windows,
)
from research.draftsim.value.teams_codes import NFLVERSE_TEAMS, POSITIONS, pack_position

HORIZON: Final = 5
FIRST_TRAIN_TARGET: Final = 2014
LAST_TRAIN_TARGET: Final = 2025
CURVE_FIRST_DRAFT: Final = 2013
CURVE_LAST_DRAFT: Final = 2021
CURVE_OBSERVED_SEASONS: Final = 4
DOLLAR_WINDOW: Final = 3
HISTORY: Final = 3
ROUNDS: Final = 7
FUTURE_DRAFTS: Final = 2
UNKNOWN_ROOKIE_AGE: Final = 22.5
# A complete regular season: every club played at least this many games (16 through 2020, 17 since).
FULL_SEASON_GAMES: Final = 16
# A first-round pick's original term: four rookie seasons and the fifth-year option (Lane 333 section 2).
ROOKIE_TERM_SEASONS: Final = 5

PoolMap = Mapping[tuple[str, int], np.ndarray]


@dataclass(frozen=True)
class Projected:
    """A player's projected `V` over the horizon, his last snap position, last share and age at the first season."""

    v_hat: tuple[float, ...]
    snap_position: str | None
    last_share: float
    age: float | None
    name: str


@dataclass(frozen=True)
class ValueFits:
    draft_year: int
    ridge: Mapping[str, RidgeFit]
    lines: Mapping[str, DollarLine]
    fallback_lines: Mapping[str, DollarLine]
    curve: Curve
    persistence: Persistence
    caps: Mapping[int, float]
    cap_growth: float
    projections: Mapping[str, Projected]
    depth: DepthTable
    observed_v: Mapping[str, float]  # V in the season before the draft, by player
    resign: ResignFits | None  # None: a club holds a player only in the seasons his deal covers
    failed_positions: frozenset[str] = field(default_factory=frozenset)
    # Lane 332's contract worth: the known caps of the years contracts were signed, and each player's first
    # season in the store (an undrafted player's veteran deal is read against it).
    signing_caps: Mapping[int, float] = field(default_factory=dict)
    first_season: Mapping[str, int] = field(default_factory=dict)

    @property
    def seasons(self) -> tuple[int, ...]:
        return tuple(range(self.draft_year, self.draft_year + HORIZON))

    def cap_list(self) -> list[float]:
        return [self.caps[s] for s in self.seasons]

    def payload(self) -> dict[str, Any]:
        return {
            "draft_year": self.draft_year,
            "ridge": {pos: fit.payload() for pos, fit in self.ridge.items()},
            "lines": {pos: line.payload() for pos, line in self.lines.items()},
            "fallback_lines": {pos: line.payload() for pos, line in self.fallback_lines.items()},
            "curve": self.curve.payload(),
            "persistence": {
                "rho": self.persistence.rho,
                "residual_slots": self.persistence.residual_slots,
                "seasons": list(self.persistence.seasons),
            },
            "caps": {str(s): c for s, c in sorted(self.caps.items())},
            "cap_growth": self.cap_growth,
            "failed_positions": sorted(self.failed_positions),
            "depth": self.depth.payload(),
            "resign": self.resign.payload() if self.resign is not None else None,
        }


def project_all(values: pd.DataFrame, ridge: Mapping[str, RidgeFit], start: int, horizon: int) -> dict[str, Projected]:
    """Every player with a season in the three before `start`, projected from `start` on."""
    recent = values[values["season"].between(start - HISTORY, start - 1)]
    by_key = recent.set_index(["player_id", "season"])["V"].to_dict()
    out: dict[str, Projected] = {}
    for record in recent.sort_values("season").groupby("player_id").tail(1).to_dict("records"):
        player = str(record["player_id"])
        fit = ridge.get(str(record["pos"]))
        if fit is None:
            continue
        history = [float(by_key.get((player, start - k), 0.0)) for k in range(1, HISTORY + 1)]
        age = float(record["age"]) + (start - int(record["season"]))
        v_hat = project_forward(fit, history, age, horizon)
        last_share = float(record["share"]) if int(record["season"]) == start - 1 else 0.0
        out[player] = Projected(tuple(v_hat), str(record["pos"]), last_share, age, str(record["name"]))
    return out


def first_seasons(values: pd.DataFrame) -> dict[str, int]:
    """Each player's first season in the store, what an undrafted player's veteran deal is read against."""
    return {str(k): int(v) for k, v in values.groupby("player_id")["season"].min().items()}


def is_veteran(contract: ContractView, first_season: Mapping[str, int]) -> bool:
    """Preregistration 1.5's veteran contract: signed after his rookie deal's year, or, undrafted, after his
    first season in the store."""
    if contract.draft_year is not None:
        return contract.year_signed > contract.draft_year
    first = first_season.get(contract.key)
    return first is not None and contract.year_signed > first


def rookie_season(contract: ContractView, season: int) -> bool:
    """Lane 333 section 2: a season inside a first-round pick's original five-year term, the option season
    included, reads as a rookie deal whatever contract is in force."""
    return (
        contract.draft_year is not None
        and contract.draft_overall is not None
        and contract.draft_overall <= FIRST_ROUND_LAST
        and season < contract.draft_year + ROOKIE_TERM_SEASONS
    )


def _priced(  # noqa: PLR0913 - the window's contracts and the reads that price them
    contracts: Sequence[ContractView],
    values: pd.DataFrame,
    ridge: Mapping[str, RidgeFit],
    caps: Mapping[int, float],
    years: Sequence[int],
    *,
    by_share: bool,
) -> list[PricedContract]:
    first_season = first_seasons(values)
    projections = {year: project_all(values[values["season"] < year], ridge, year, 1) for year in years}
    out: list[PricedContract] = []
    for contract in contracts:
        if contract.year_signed not in projections or contract.apy <= 0 or contract.position is None:
            continue
        if not is_veteran(contract, first_season) or contract.year_signed not in caps:
            continue
        projected = projections[contract.year_signed].get(contract.key)
        if projected is None:
            continue
        x = projected.last_share if by_share else projected.v_hat[0]
        out.append(PricedContract(contract.position, x, contract.apy / caps[contract.year_signed]))
    return out


def fit_curve_from(draft_picks: pd.DataFrame, values: pd.DataFrame, draft_year: int) -> Curve:
    """The realised value curve from the drafts with five seasons observed before `draft_year`."""
    last = min(CURVE_LAST_DRAFT, draft_year - 1 - CURVE_OBSERVED_SEASONS)
    return fit_curve(drafted_outcomes(draft_picks, values, range(CURVE_FIRST_DRAFT, last + 1)))


def fit_persistence_from(games: pd.DataFrame) -> Persistence:
    """Persistence from the complete regular seasons in `games`."""
    counts = (
        pd.concat([games["home_team"], games["away_team"]])
        .groupby(pd.concat([games["season"], games["season"]]))
        .value_counts()
    )
    complete = sorted({int(s) for (s, _t), n in counts.items() if n >= FULL_SEASON_GAMES})
    return fit_persistence(win_percentages(games[games["season"].isin(complete)]))


def fit_values(
    inputs: PackInputs,
    failed_positions: frozenset[str] = frozenset(),
    curve: Curve | None = None,
    persistence: Persistence | None = None,
    *,
    resign: ResignChoice | None = None,
) -> ValueFits:
    """Every fit a pack for `inputs.draft_year` reads; `curve` and `persistence` given replace their own
    fits (the trade gate's past packs, amendment A3). `resign` chooses the re-sign piece (Lane 318): the
    model in a round's features or the labeled rates, none when None (the trade gate's past packs, judged
    without it)."""
    year = inputs.draft_year
    values = onfield_values(inputs.seasons)
    targets = range(FIRST_TRAIN_TARGET, min(LAST_TRAIN_TARGET, year - 1) + 1)
    ridge = fit_positions(pairs(values, targets))
    seasons = range(year - DOLLAR_WINDOW - 1, year + HORIZON)
    caps, growth = project_caps(inputs.caps_known, list(seasons))
    window = [y for y in range(year - DOLLAR_WINDOW, year) if y in inputs.caps_known]
    lines = fit_dollar_lines(_priced(inputs.contracts, values, ridge, caps, window, by_share=False))
    fallback = fit_dollar_lines(_priced(inputs.contracts, values, ridge, caps, window, by_share=True))
    curve = curve or fit_curve_from(inputs.draft_picks, values, year)
    persistence = persistence or fit_persistence_from(inputs.games)
    depth = fit_depth(inputs.seasons, depth_seasons(year))
    last = values[values["season"] == year - 1]
    observed = {str(p): float(v) for p, v in zip(last["player_id"], last["V"], strict=True)}
    resign_fits = (
        None if resign is None else fit_resign(inputs.contracts, values, {**inputs.caps_known, **caps}, year, resign)
    )
    return ValueFits(
        year, ridge, lines, fallback, curve, persistence, caps, growth,
        project_all(values, ridge, year, HORIZON), depth, observed, resign_fits, failed_positions,
        dict(inputs.caps_known), first_seasons(values),
    )  # fmt: skip


@dataclass(frozen=True)
class PackPlayer:
    player_id: str
    name: str
    team: str
    position: str
    age: float
    worth_by_season: tuple[float, ...]
    lines: tuple[ContractLine | None, ...]
    bonus_after_horizon: float
    # Lane 332: a veteran's contract-blended worth, what the trade valuation reads; None for a rookie deal.
    trade_worth_by_season: tuple[float, ...] | None = None
    # Lane 333: which seasons read as a veteran's (the blend and the premium); None reads every season as one when
    # he carries trade worth.
    veteran_by_season: tuple[bool, ...] | None = None

    @property
    def trade_worth(self) -> tuple[float, ...]:
        return self.trade_worth_by_season if self.trade_worth_by_season is not None else self.worth_by_season

    @property
    def covered(self) -> tuple[bool, ...]:
        """The seasons his deal holds him: a line that is not a void year."""
        return tuple(line is not None and not line.void for line in self.lines)


@dataclass(frozen=True)
class TeamPieces:
    window: Window
    weights: tuple[float, ...]
    need: Mapping[str, float]
    cap: Sequence[Mapping[str, int]]


@dataclass(frozen=True)
class Core:
    fits: ValueFits
    players: Mapping[str, PackPlayer]
    teams: Mapping[str, TeamPieces]
    slot_value: Mapping[int, tuple[float, ...]]
    rookie_caps: Mapping[int, tuple[float, ...]]
    strength: Mapping[str, float]
    neutral_weights: tuple[float, ...]
    resigns: Mapping[str, Resign] = field(default_factory=dict)
    pending: Mapping[str, PackPlayer] = field(default_factory=dict)
    # Each position's league median held worth, what `need` reads a club against (Lane 324).
    need_medians: Mapping[str, float] = field(default_factory=dict)


def _synthetic_lines(contract: ContractView) -> dict[int, ContractLine]:
    """A contract the source gives no year lines for: its average per year in each season it runs."""
    return {
        season: ContractLine(season, contract.team, contract.apy, contract.apy, 0.0, 0.0, False)
        for season in range(contract.year_signed, contract.year_signed + contract.years)
    }


def _lines_of(contract: ContractView) -> Mapping[int, ContractLine]:
    return contract.lines or _synthetic_lines(contract)


def rostered(contracts: Sequence[ContractView], season: int, *, live: bool) -> dict[str, ContractView]:
    """Each player's contract in force in `season`: the latest signed with a line that season (the
    live pack also requires the source to call it active)."""
    best: dict[str, ContractView] = {}
    for contract in contracts:
        if live and not contract.active:
            continue
        if season not in _lines_of(contract):
            continue
        held = best.get(contract.key)
        if held is None or (contract.year_signed, contract.apy) > (held.year_signed, held.apy):
            best[contract.key] = contract
    return best


def _player(
    contract: ContractView, fits: ValueFits, caps: Sequence[float], *, by_season: bool = True
) -> PackPlayer | None:
    """A player under `contract`; `by_season` False reads every season of a veteran contract as a veteran's (a pending
    free agent, whose re-sign is a new contract, Lane 333 section 2)."""
    projected = fits.projections.get(contract.key)
    position = contract.position or (pack_position(projected.snap_position) if projected else None)
    if position is None:
        return None
    lines_by_season = _lines_of(contract)
    seasons = fits.seasons
    line_tuple = tuple(lines_by_season.get(s) for s in seasons)
    team = lines_by_season[seasons[0]].team if seasons[0] in lines_by_season else contract.team
    if position in fits.failed_positions:
        share = projected.last_share if projected else 0.0
        shares = [fits.fallback_lines[position].share(share)] * HORIZON
    else:
        v_hat = projected.v_hat if projected else (0.0,) * HORIZON
        shares = [fits.lines[position].share(v) for v in v_hat]
    worth = tuple(round(share * cap / POINT, 3) for share, cap in zip(shares, caps, strict=True))
    after = sum(line.prorated_bonus for s, line in lines_by_season.items() if s > seasons[-1])
    age = (
        projected.age if projected and projected.age else UNKNOWN_ROOKIE_AGE + (fits.draft_year - contract.year_signed)
    )
    name = contract.name or (projected.name if projected else contract.key)
    blended = _trade_worth(contract, fits, model=worth, position=position, projected=projected)
    trade, veteran = season_trade_worth(contract, seasons, blended, worth) if by_season else (blended, None)
    return PackPlayer(contract.key, name, team, position, round(age, 1), worth, line_tuple, after, trade, veteran)


def season_trade_worth(
    contract: ContractView, seasons: Sequence[int], blended: Sequence[float] | None, model: Sequence[float]
) -> tuple[tuple[float, ...] | None, tuple[bool, ...] | None]:
    """Lane 333 section 2: a veteran contract's trade worth season by season, model worth in a rookie season, and
    which seasons read as a veteran's; (None, None) for a rookie deal."""
    if blended is None:
        return None, None
    veteran = tuple(not rookie_season(contract, s) for s in seasons)
    return tuple(b if v else m for b, v, m in zip(blended, veteran, model, strict=True)), veteran


def _trade_worth(
    contract: ContractView,
    fits: ValueFits,
    *,
    model: tuple[float, ...],
    position: str,
    projected: Projected | None,
) -> tuple[float, ...] | None:
    """Lane 332 section 2: a veteran's contract-blended worth, None for a rookie deal."""
    if not is_veteran(contract, fits.first_season):
        return None
    return contract_worth(
        apy=contract.apy, year_signed=contract.year_signed, draft_year=fits.draft_year,
        signing_caps=fits.signing_caps, caps=fits.cap_list(), model=model, fit=fits.ridge.get(position),
        level=projected.v_hat[0] if projected else 0.0, age_now=projected.age if projected else None,
    )  # fmt: skip


def _rookie_caps(inputs: PackInputs, fits: ValueFits, last_slot: int) -> dict[int, tuple[float, ...]]:
    if not inputs.rookie_scale or inputs.rookie_scale_year is None:
        raise ValueError("the rookie scale (nfl_rookie_scale) holds no draft year at or before the pack's.")
    grow = (
        fits.caps[fits.draft_year] / fits.caps[inputs.rookie_scale_year]
        if inputs.rookie_scale_year in fits.caps
        else 1.0
    )
    largest = max(inputs.rookie_scale)
    out: dict[int, tuple[float, ...]] = {}
    for slot in range(1, last_slot + 1):
        years = inputs.rookie_scale[min(slot, largest)]
        total = sum(years) * grow
        raw = rookie_cap_by_season(total, years[0] * grow, HORIZON)
        out[slot] = tuple(float(x) for x in raw)
    return out


def projected_pools(projections: Mapping[str, Projected]) -> dict[tuple[str, int], np.ndarray]:
    """Every projected `V` by position (his snap position) and horizon index, the pool a future expiry ranks in."""
    pools: dict[tuple[str, int], list[float]] = {}
    for projected in projections.values():
        position = pack_position(projected.snap_position)
        if position is None:
            continue
        for k, v in enumerate(projected.v_hat):
            pools.setdefault((position, k), []).append(v)
    return {key: np.asarray(values, dtype=float) for key, values in pools.items()}


def _expiry(player: PackPlayer, contract: ContractView, fits: ValueFits, reads: SeasonReads, pools: PoolMap) -> Expiry:
    """Round 2 preregistration 7: shares and the starter flag from the last season observed, worth and its rank
    observed before the draft year and projected from it."""
    end = contract_end(contract)
    k = end - fits.draft_year
    projected = fits.projections.get(player.player_id)
    read = reads.read(player.player_id, player.position, min(end, fits.draft_year - 1))
    if k < 0:
        v = fits.observed_v.get(player.player_id, 0.0)
    else:
        v = projected.v_hat[k] if projected is not None and k < len(projected.v_hat) else 0.0
        pool = pools.get((player.position, k), np.empty(0))
        read = replace(read, rank=scaled_rank(v, pool, player.position))
    return Expiry(contract, player.position, end, v, player.age + k, read, known_by=min(end, fits.draft_year - 1))


def _roster(
    core_players: Mapping[str, PackPlayer], resigns: Mapping[str, Resign], fits: ValueFits, *, trade: bool = False
) -> list[RosterPlayer]:
    roster = []
    for p in core_players.values():
        resign = resigns.get(p.player_id)
        held = (
            held_after(fits.seasons, p.covered, resign.end, resign.probability)
            if resign is not None
            else tuple(float(c) for c in p.covered)
        )
        worth = p.trade_worth if trade else p.worth_by_season
        roster.append(RosterPlayer(p.player_id, p.team, p.position, worth, held))
    return roster


def core_roster(core: Core, *, trade: bool = False) -> list[RosterPlayer]:
    """The core's players and pending free agents as the team pieces read them (held share by season); with
    `trade`, at their trade worth (Lane 332), as the upgrade rule's holdings read them."""
    return _roster({**core.players, **core.pending}, core.resigns, core.fits, trade=trade)


def _resign_costs(resigns: Mapping[str, Resign], teams_of: Mapping[str, str]) -> dict[tuple[str, int], float]:
    out: dict[tuple[str, int], float] = {}
    for key, resign in resigns.items():
        for season in resign.seasons:
            out[teams_of[key], season] = (
                out.get((teams_of[key], season), 0.0) + resign.probability * resign.expected_apy
            )
    return out


def _with_resigns(
    inputs: PackInputs,
    fits: ValueFits,
    contracts: Mapping[str, ContractView],
    players: Mapping[str, PackPlayer],
    *,
    live: bool,
) -> tuple[dict[str, Resign], dict[str, PackPlayer]]:
    """The re-sign reads of rostered players and pending free agents, and the pending free agents themselves."""
    if fits.resign is None:
        return {}, {}
    caps = fits.cap_list()
    free = pending_contracts(inputs.contracts, fits.draft_year, contracts, live=live)
    pending: dict[str, PackPlayer] = {}
    for key, contract in free.items():
        player = _player(contract, fits, caps, by_season=False)
        if player is not None:
            pending[key] = replace(player, team=club_at(contract, fits.draft_year - 1))
    every = {**contracts, **free}
    pools = projected_pools(fits.projections)
    expiries = [_expiry(p, every[key], fits, fits.resign.reads, pools) for key, p in {**players, **pending}.items()]
    resigns = read_resigns(
        fits.resign,
        expiries,
        ClubBooks(inputs.contracts, fits.resign.rounds),
        {**inputs.caps_known, **fits.caps},
        fits.seasons,
    )
    return resigns, pending


def build_core(inputs: PackInputs, fits: ValueFits, last_slot: int, *, live: bool) -> Core:
    caps = fits.cap_list()
    contracts = rostered(inputs.contracts, fits.draft_year, live=live)
    players = {key: p for key, c in contracts.items() if (p := _player(c, fits, caps)) is not None}
    resigns, pending = _with_resigns(inputs, fits, contracts, players, live=live)
    roster = _roster({**players, **pending}, resigns, fits)
    teams = list(NFLVERSE_TEAMS)
    team_needs = needs(roster, teams, fits.depth.weights)
    worth = roster_worth(roster, teams)
    team_windows = windows(worth)
    cap_lines = [
        CapLine(p.team, s, line.cap_number, dead=False)
        for p in players.values()
        for s, line in zip(fits.seasons, p.lines, strict=True)
        if line is not None
    ]
    teams_of = {key: p.team for key, p in {**players, **pending}.items()}
    ledger = cap_ledger(cap_lines, teams, fits.seasons, caps, _resign_costs(resigns, teams_of))
    pieces = {
        team: TeamPieces(
            team_windows[team], tuple(season_weights(team_windows[team], caps)), team_needs[team], ledger[team]
        )
        for team in teams
    }
    rookie = _rookie_caps(inputs, fits, last_slot)
    mix = position_mix(inputs.draft_picks[inputs.draft_picks["season"] >= CURVE_FIRST_DRAFT], last_slot)
    slots = {
        slot: tuple(slot_surplus(slot, fits.curve, lines_for(fits), mix[slot], rookie[slot], caps))
        for slot in range(1, last_slot + 1)
    }
    return Core(
        fits, players, pieces, slots, rookie, strength_slots(worth), tuple(season_weights("middle", caps)),
        resigns, pending, league_medians(roster, teams, fits.depth.weights),
    )  # fmt: skip


def lines_for(fits: ValueFits) -> dict[str, DollarLine]:
    return {pos: fits.fallback_lines[pos] if pos in fits.failed_positions else fits.lines[pos] for pos in POSITIONS}


def future_pick(core: Core, season: int, round_number: int, original_team: str | None) -> tuple[float, list[float]]:
    k = season - core.fits.draft_year
    strength = core.strength.get(original_team or "", (len(NFLVERSE_TEAMS) + 1) / 2)
    return future_pick_surplus(round_number, k, strength, core.fits.persistence, core.slot_value, HORIZON)


def future_picks(core: Core, owners: Mapping[tuple[int, int, str], str]) -> list[dict[str, Any]]:
    """Rounds 1 to 7 of the two drafts after the pack's, each with its owner (its original team when the
    ownership table holds no row for it)."""
    out: list[dict[str, Any]] = []
    for k in range(1, FUTURE_DRAFTS + 1):
        season = core.fits.draft_year + k
        for round_number in range(1, ROUNDS + 1):
            for team in NFLVERSE_TEAMS:
                expected, surplus = future_pick(core, season, round_number, team)
                out.append({"season": season, "round": round_number, "original_team": team,
                            "owner_team": owners.get((season, round_number, team), team),
                            "expected_overall": expected, "surplus_by_season": surplus})  # fmt: skip
    return out
