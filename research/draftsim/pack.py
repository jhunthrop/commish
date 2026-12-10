"""THE DRAFT PACK (contracts §1): one versioned JSON document the API reads, built from the value pieces.

`build_pack` reads the store as of `now`, fits, builds every section, validates the document against
`shared/fixtures/nfl-draft/pack.schema.json` and the alignment rules JSON Schema cannot state, and
returns it with a summary. `publish_pack` writes it gzipped to the run store at
`draftsim/packs/<version>.json.gz`, then the pointer `draftsim/packs/latest.json`, and to
`research.model_artifacts` (name `draftsim_pack`, the next integer version). The fitted pieces go to
`model_artifacts` as `draftsim/value-fits` beside it.

The board (`read_board`, Lane 317) is the mean of each prospect's place over every board in use, each board's
latest read on or before `now`. The boards differ in depth (ESPN 100, PFF 328, PFN 388 on 2026-12-09), so a
board he is absent from counts as `max(depth + 1, mean of his listed ranks)`, depth being that read's entry
count: a short board he would have made counts against him, one he was too deep to make says nothing. Ranked
again by that mean; ties go to the best single rank, then the name. A past class read only from College
Football Data's pre-draft ranks is one board, so its order is that board's.

Lane 318 adds who each team re-signs: a player whose deal ends inside the horizon carries `resign`, the pending
free agents (deals ending the season before the draft) are listed beside the players, and each cap line carries
the expected cost of the re-signings (contracts §1 amendment).
"""

import gzip
import json
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final, Protocol

import jsonschema
from sqlalchemy import Connection, text

from research.draftsim.value.build import (
    Core,
    PackPlayer,
    ValueFits,
    build_core,
    fit_values,
    future_picks,
)
from research.draftsim.value.expiring import Resign, ResignChoice
from research.draftsim.value.gm import GmProfile, profiles
from research.draftsim.value.load import PackInputs
from research.draftsim.value.prospects import prospect_worth
from research.draftsim.value.resign import FEATURE_SETS
from research.draftsim.value.resign_events import draft_rounds
from research.draftsim.value.results import GateRecord
from research.draftsim.value.teams_codes import NFLVERSE_TEAMS, POSITIONS, TEAM_NAMES, current_team_code, pack_position
from research.draftsim.value.trade_terms import TradeTerms
from research.errors import ResearchError
from research.model.artifacts import publish_artifact
from research.web_contract import contract_dir

PACK_SCHEMA_VERSION: Final = 1
PACK_ARTIFACT: Final = "draftsim_pack"
FITS_ARTIFACT: Final = "draftsim/value-fits"
PACK_PREFIX: Final = "draftsim/packs"
LATEST_KEY: Final = f"{PACK_PREFIX}/latest.json"
# The need rule's numbers are carried at this precision, enough that the engine's recomputed need matches the
# pack's three-decimal need.
NEED_RULE_DIGITS: Final = 6
_SCHEMA_PARTS: Final = ("shared", "fixtures", "nfl-draft", "pack.schema.json")


class PackError(ResearchError, ValueError):
    """The pack cannot be built or breaks its contract; nothing is written."""


class PackStore(Protocol):
    def put(self, key: str, body: bytes, content_type: str) -> None: ...


def pack_schema_path(environ: dict[str, str] | os._Environ[str] = os.environ) -> Path:
    """The pack's JSON Schema beside the web contract: the repository's `shared/` or the image's copy."""
    return contract_dir(environ).parent.joinpath(*_SCHEMA_PARTS)


def pack_version(draft_year: int, built_at: datetime) -> str:
    return f"{draft_year}-{built_at.astimezone(UTC):%Y%m%dT%H%MZ}"


@dataclass(frozen=True)
class OrderPick:
    overall: int
    round: int
    pick_in_round: int
    original_team: str
    owner_team: str
    comp: bool
    tie_broken_by: str | None


@dataclass(frozen=True)
class BoardProspect:
    prospect_id: str
    name: str
    position: str
    school: str
    board_rank: int
    position_rank: int


@dataclass(frozen=True)
class PackSources:
    """What the pack reads beyond the value inputs: the order, pick owners, the board, the GM inputs."""

    order: Sequence[OrderPick]
    order_final: bool
    future_owners: Mapping[tuple[int, int, str], str]
    prospects: Sequence[BoardProspect]
    gate: GateRecord
    # The trade terms the pack carries (Lane 333, `draftsim/trade-terms`); None carries none.
    terms: TradeTerms | None = None


def _money(value: float) -> int:
    return max(0, round(value))


def _player_json(player: PackPlayer, seasons: Sequence[int], resign: Resign | None) -> dict[str, Any]:
    contract = [
        {"season": season, "cap_number": _money(line.cap_number), "base_salary": _money(line.base_salary),
         "prorated_bonus": _money(line.prorated_bonus), "guaranteed_salary": _money(line.guaranteed_salary),
         "void": line.void}
        for season, line in zip(seasons, player.lines, strict=True)
        if line is not None
    ]  # fmt: skip
    out = {"player_id": player.player_id, "name": player.name, "team": player.team, "position": player.position,
           "age": player.age, "worth_by_season": list(player.worth_by_season), "contract": contract,
           **_trade_worth_json(player)}  # fmt: skip
    return out if resign is None else {**out, "resign": resign.payload()}


def _trade_worth_json(player: PackPlayer) -> dict[str, Any]:
    """A veteran's contract-blended worth (Lane 332) and which seasons read as a veteran's (Lane 333), absent for a
    rookie deal."""
    if player.trade_worth_by_season is None:
        return {}
    out: dict[str, Any] = {"trade_worth_by_season": list(player.trade_worth_by_season)}
    if player.veteran_by_season is not None:
        out["veteran_by_season"] = list(player.veteran_by_season)
    return out


def _pending_json(player: PackPlayer, resign: Resign | None) -> dict[str, Any]:
    out = {"player_id": player.player_id, "name": player.name, "team": player.team, "position": player.position,
           "age": player.age, "worth_by_season": list(player.worth_by_season), **_trade_worth_json(player)}  # fmt: skip
    return out if resign is None else {**out, "resign": resign.payload()}


def _team_json(core: Core, team: str, gm: GmProfile) -> dict[str, Any]:
    pieces = core.teams[team]
    return {"team": team, "name": TEAM_NAMES[team], "window": pieces.window, "season_weights": list(pieces.weights),
            "need": {pos: pieces.need[pos] for pos in POSITIONS}, "cap": [dict(c) for c in pieces.cap],
            "gm": gm.payload()}  # fmt: skip


def _prospects_json(core: Core, prospects: Sequence[BoardProspect]) -> list[dict[str, Any]]:
    fits, caps = core.fits, core.fits.cap_list()
    lines = {pos: fits.fallback_lines[pos] if pos in fits.failed_positions else fits.lines[pos] for pos in POSITIONS}
    return [
        {"prospect_id": p.prospect_id, "name": p.name, "position": p.position, "school": p.school,
         "board_rank": p.board_rank, "position_rank": p.position_rank,
         "worth_by_season": [round(x, 3) for x in prospect_worth(fits.curve, lines, p.position, p.board_rank, caps)]}
        for p in sorted(prospects, key=lambda p: p.board_rank)
    ]  # fmt: skip


def assemble(
    core: Core, sources: PackSources, gm: Mapping[str, GmProfile], built_at: datetime, caps_known: Mapping[int, float]
) -> dict[str, Any]:
    fits = core.fits
    seasons = list(fits.seasons)
    return {
        "schema": PACK_SCHEMA_VERSION,
        "version": pack_version(fits.draft_year, built_at),
        "built_at": built_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "draft_year": fits.draft_year,
        "league_year": fits.draft_year,
        "seasons": seasons,
        "cap": [{"season": s, "cap": round(fits.caps[s]), "projected": s not in caps_known} for s in seasons],
        "fallbacks": [{"piece": f.piece, "label": f.label} for f in sources.gate.fallbacks],
        "order": {"final": sources.order_final, "picks": [vars(p) for p in sources.order]},
        "future_picks": future_picks(core, sources.future_owners),
        "slot_value": [{"overall": n, "surplus_by_season": list(v)} for n, v in sorted(core.slot_value.items())],
        "rookie_scale": [{"overall": n, "cap_by_season": [round(x) for x in v]} for n, v in sorted(core.rookie_caps.items())],
        "teams": [_team_json(core, team, gm[team]) for team in NFLVERSE_TEAMS],
        "players": [_player_json(p, seasons, core.resigns.get(p.player_id))
                    for p in sorted(core.players.values(), key=lambda p: p.player_id)],
        "pending_free_agents": [_pending_json(p, core.resigns.get(p.player_id))
                                for p in sorted(core.pending.values(), key=lambda p: p.player_id)],
        "prospects": _prospects_json(core, sources.prospects),
        **_need_rule_json(core),
        **(sources.terms.pack_fields() if sources.terms else {}),
    }  # fmt: skip


def _need_rule_json(core: Core) -> dict[str, Any]:
    """What the engine needs to read need live (Lane 324): the league median by position and the depth weights."""
    if not core.need_medians:
        return {}
    weights = core.fits.depth.weights
    return {"teams_median_by_position": {pos: round(core.need_medians[pos], NEED_RULE_DIGITS) for pos in POSITIONS},
            "need_depth_weights": {pos: [round(w, NEED_RULE_DIGITS) for w in weights[pos]] for pos in POSITIONS}}  # fmt: skip


def _check_alignment(pack: Mapping[str, Any]) -> None:
    width = len(pack["seasons"])
    for section, field in (("future_picks", "surplus_by_season"), ("slot_value", "surplus_by_season"),
                           ("rookie_scale", "cap_by_season"), ("players", "worth_by_season"),
                           ("prospects", "worth_by_season"), ("pending_free_agents", "worth_by_season")):  # fmt: skip
        for entry in pack.get(section, []):
            if len(entry[field]) != width:
                raise PackError(f"{section}.{field} has {len(entry[field])} entries; seasons has {width}.")
    for team in pack["teams"]:
        if len(team["season_weights"]) != width:
            raise PackError(f"{team['team']} season_weights is not aligned to seasons.")
    last = pack["order"]["picks"][-1]["overall"] if pack["order"]["picks"] else 0
    if {e["overall"] for e in pack["slot_value"]} != set(range(1, last + 1)):
        raise PackError(f"slot_value must cover every overall slot 1..{last}.")


def validate_pack(pack: Mapping[str, Any], schema_path: Path) -> None:
    schema = json.loads(schema_path.read_text())
    try:
        jsonschema.validate(pack, schema, format_checker=jsonschema.FormatChecker())
    except jsonschema.ValidationError as error:
        location = "/".join(str(p) for p in error.absolute_path)
        raise PackError(f"the pack breaks its schema at {location or 'the root'}: {error.message}") from error
    _check_alignment(pack)


@dataclass(frozen=True)
class PackSummary:
    version: str
    players: int
    prospects: int
    order_picks: int
    order_final: bool
    future_picks: int
    fallbacks: tuple[str, ...]
    windows: Mapping[str, int]

    def line(self) -> str:
        windows = ", ".join(f"{k} {v}" for k, v in sorted(self.windows.items()))
        fallbacks = ", ".join(self.fallbacks) or "none"
        return (
            f"pack {self.version}: {self.players} players, {self.prospects} prospects, {self.order_picks} picks "
            f"(final {str(self.order_final).lower()}), {self.future_picks} future picks, windows {windows}, "
            f"fallbacks {fallbacks}"
        )


def summarize(pack: Mapping[str, Any]) -> PackSummary:
    windows: dict[str, int] = {}
    for team in pack["teams"]:
        windows[team["window"]] = windows.get(team["window"], 0) + 1
    return PackSummary(
        pack["version"], len(pack["players"]), len(pack["prospects"]), len(pack["order"]["picks"]),
        pack["order"]["final"], len(pack["future_picks"]), tuple(f["piece"] for f in pack["fallbacks"]), windows,
    )  # fmt: skip


def build_from(inputs: PackInputs, sources: PackSources, built_at: datetime) -> tuple[dict[str, Any], ValueFits]:
    """The pack from loaded inputs, pure apart from the schema file read."""
    if not sources.order:
        raise PackError(f"the {inputs.draft_year} draft order is empty; the pack needs every slot.")
    gate = sources.gate.for_pack()
    sources = replace(sources, gate=gate)
    core, fits = live_core(inputs, gate, max(p.overall for p in sources.order))
    gm = profiles(sources.gate.m0, inputs.trades, inputs.draft_picks, sources.gate.overpayments, NFLVERSE_TEAMS)
    return assemble(core, sources, gm, built_at, inputs.caps_known), fits


def live_core(inputs: PackInputs, gate: GateRecord, last_slot: int) -> tuple[Core, ValueFits]:
    """The pack's value pieces for `inputs` under a gates record already read `for_pack`."""
    choice = ResignChoice(gate.resign_model, draft_rounds(inputs.draft_picks), FEATURE_SETS[gate.resign_round])
    fits = fit_values(inputs, gate.failed_positions, resign=choice)
    return build_core(inputs, fits, last_slot, live=True), fits


@dataclass(frozen=True)
class BoardListing:
    """One prospect's rank on one board's latest read."""

    source: str
    prospect_id: str
    rank: int


def board_order(listings: Sequence[BoardListing], names: Mapping[str, str]) -> list[tuple[str, float]]:
    """Every listed prospect with his mean place over the boards, best first (the averaging rule above).

    A board he is absent from counts as `max(depth + 1, mean of his listed ranks)`: a short board he would have
    made counts against him, one he was too deep to make says nothing. Ties go to the best single rank, then
    the name."""
    depths: dict[str, int] = {}
    ranks: dict[str, dict[str, int]] = {}
    for listing in listings:
        depths[listing.source] = depths.get(listing.source, 0) + 1
        ranks.setdefault(listing.prospect_id, {})[listing.source] = listing.rank
    means: list[tuple[float, int, str, str]] = []
    for prospect_id, listed in ranks.items():
        listed_mean = sum(listed.values()) / len(listed)
        places = [listed.get(source, max(depth + 1, listed_mean)) for source, depth in depths.items()]
        means.append((sum(places) / len(places), min(listed.values()), names[prospect_id], prospect_id))
    return [(prospect_id, mean) for mean, _, _, prospect_id in sorted(means)]


def read_board(conn: Connection, draft_year: int, now: datetime) -> list[BoardProspect]:
    """The class's board as of `now`: each board's latest read on or before `now`, averaged, ranked again."""
    rows = (
        conn.execute(
            text(
                "with reads as (select b.source, max(b.read_on) as read_on from research.prospect_board_ranks b "
                "join research.prospects p on p.prospect_id = b.prospect_id where p.draft_year = :y "
                "and b.read_on <= :d group by b.source) "
                "select p.prospect_id, p.name, p.position, coalesce(p.school, '') as school, b.source, b.rank "
                "from reads r join research.prospect_board_ranks b on b.source = r.source and b.read_on = r.read_on "
                "join research.prospects p on p.prospect_id = b.prospect_id and p.draft_year = :y"
            ),
            {"y": draft_year, "d": now.date()},
        )
        .mappings()
        .all()
    )
    prospects = {row["prospect_id"]: row for row in rows}
    listings = [BoardListing(row["source"], row["prospect_id"], int(row["rank"])) for row in rows]
    board: list[BoardProspect] = []
    by_position: dict[str, int] = {}
    order = board_order(listings, {pid: str(row["name"]) for pid, row in prospects.items()})
    for place, (prospect_id, _) in enumerate(order, start=1):
        row = prospects[prospect_id]
        position = pack_position(row["position"])
        if position is None:
            continue
        by_position[position] = by_position.get(position, 0) + 1
        board.append(BoardProspect(prospect_id, row["name"], position, row["school"], place, by_position[position]))
    return board


def read_future_owners(conn: Connection, draft_year: int) -> dict[tuple[int, int, str], str]:
    rows = conn.execute(
        text(
            "select pick_season, round, original_team, owner_team from research.nfl_pick_ownership "
            "where pick_season in (:a, :b) and comp_seq = 0"
        ),
        {"a": draft_year + 1, "b": draft_year + 2},
    ).all()
    return {(int(s), int(r), current_team_code(o)): current_team_code(w) for s, r, o, w in rows}


def publish_pack(conn: Connection, store: PackStore, pack: Mapping[str, Any], fits: ValueFits) -> int:
    """Run store first (the pack, then the pointer), then the artifact rows; returns the artifact version."""
    version = str(pack["version"])
    body = gzip.compress(json.dumps(pack, separators=(",", ":")).encode(), mtime=0)
    store.put(f"{PACK_PREFIX}/{version}.json.gz", body, "application/gzip")
    pointer = {"version": version, "built_at": pack["built_at"]}
    store.put(LATEST_KEY, json.dumps(pointer).encode(), "application/json")
    built_at = datetime.fromisoformat(str(pack["built_at"]).replace("Z", "+00:00"))
    next_version = int(
        conn.execute(
            text("select coalesce(max(version), 0) + 1 from research.model_artifacts where name = :n"),
            {"n": PACK_ARTIFACT},
        ).scalar_one()
    )
    publish_artifact(conn, PACK_ARTIFACT, next_version, pack, built_at, f"draftsim pack {version}")
    fits_version = int(
        conn.execute(
            text("select coalesce(max(version), 0) + 1 from research.model_artifacts where name = :n"),
            {"n": FITS_ARTIFACT},
        ).scalar_one()
    )
    publish_artifact(conn, FITS_ARTIFACT, fits_version, fits.payload(), built_at, f"the value fits of pack {version}")
    return next_version
