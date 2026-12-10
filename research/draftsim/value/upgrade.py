"""TRADE VALUE IS THE UPGRADE OVER THE STARTERS (Lane 329,
docs/research/2026-12-10-nfl-draft-upgrade-value-preregistration.md).

Each club's holdings by position and season (rule 2.1), the neutral club of league-median starters (rule 2.4),
the frames that carry them, and `r[pos]` (section 3): the draft capital a position spends per starter point it
finds, over the league's, shrunk toward 1 by its hits.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import median
from typing import Any, Final

import numpy as np
import pandas as pd
from sqlalchemy import Connection, text

from research.draftsim.value.build import Core, core_roster, lines_for
from research.draftsim.value.frame import Club, Frame, Holdings, PlayerAsset
from research.draftsim.value.money import POINT
from research.draftsim.value.target import BoardPlace, pick_values
from research.draftsim.value.teams_codes import NFLVERSE_TEAMS, POSITIONS, STARTERS, pack_position

RATE_DRAFTS: Final = range(2012, 2023)
STARTER_SEASONS: Final = range(2013, 2025)
HIT_SEASONS: Final = 3
RATE_SHRINK_HITS: Final = 20.0
RATE_CLIP: Final = (0.1, 10.0)
RATE_DIGITS: Final = 6
BANDS: Final = (("1", (1,)), ("2", (2,)), ("3", (3,)), ("4-7", (4, 5, 6, 7)))


# --- holdings and the neutral club (rules 2.1 and 2.4) ---


def club_holdings(core: Core) -> dict[str, dict[str, dict[str, tuple[float, ...]]]]:
    """Per club, position and player: his held worth by season (held share x worth), players and pending free
    agents alike."""
    out: dict[str, dict[str, dict[str, tuple[float, ...]]]] = {t: defaultdict(dict) for t in NFLVERSE_TEAMS}
    for p in core_roster(core):
        if p.team in out:
            out[p.team][p.position][p.player_id] = tuple(p.held_worth(s) for s in range(len(p.worth_by_season)))
    return {team: dict(by_pos) for team, by_pos in out.items()}


def median_club(clubs: Mapping[str, Mapping[str, Mapping[str, tuple[float, ...]]]], horizon: int) -> Holdings:
    """Rule 2.4: per position, `k` entries, slot `i` holding the median over the clubs of each club's `i`-th
    largest holding in each season (0 when it holds fewer)."""
    out: dict[str, dict[str, tuple[float, ...]]] = {}
    for pos in POSITIONS:
        k = STARTERS[pos]
        columns: list[list[float]] = [[0.0] * horizon for _ in range(k)]
        for s in range(horizon):
            ranked = [
                sorted((v[s] for v in clubs[team].get(pos, {}).values()), reverse=True) + [0.0] * k for team in clubs
            ]
            for i in range(k):
                columns[i][s] = float(median(r[i] for r in ranked))
        out[pos] = {f"median:{pos}:{i + 1}": tuple(columns[i]) for i in range(k)}
    return out


def upgrade_frames(
    core: Core, board: Sequence[BoardPlace] | None, rates: Mapping[str, float]
) -> tuple[dict[str, Frame], Frame]:
    """Every club's frame under the rule (its holdings, picks by round 3's pick rule when a board is given) and
    the neutral one."""
    clubs = club_holdings(core)
    frames: dict[str, Frame] = {}
    for team, pieces in core.teams.items():
        picks = pick_values(core, board, pieces.weights, pieces.need) if board else {}
        frames[team] = Frame(pieces.weights, pieces.need, picks, Club(clubs.get(team, {}), rates))
    neutral = Frame(core.neutral_weights, {}, club=Club(median_club(clubs, len(core.neutral_weights)), rates))
    return frames, neutral


def player_asset_from(core: Core, player_id: str) -> PlayerAsset | None:
    """A rostered player as a trade asset with his re-sign rights."""
    player = core.players.get(player_id)
    if player is None:
        return None
    resign = core.resigns.get(player_id)
    lines = player.lines
    seasons = core.fits.seasons
    return PlayerAsset(
        player.player_id, player.position, player.worth_by_season,
        tuple(line.cap_number if line else 0.0 for line in lines),
        tuple(line.prorated_bonus if line else 0.0 for line in lines),
        player.covered, player.bonus_after_horizon,
        resign.probability if resign else 0.0, resign.expected_apy if resign else 0.0,
        tuple(seasons.index(s) for s in resign.seasons if s in seasons) if resign else (),
    )  # fmt: skip


# --- r[pos] (section 3) ---


def read_rate_picks(conn: Connection) -> pd.DataFrame:
    """Every pick of the rate drafts: season, overall, round, player and position."""
    result = conn.execute(
        text(
            "select season, pick, round, player_id, position from research.nfl_draft_picks "
            "where season between :a and :b"
        ),
        {"a": RATE_DRAFTS[0], "b": RATE_DRAFTS[-1]},
    )
    return pd.DataFrame(result.mappings().all(), columns=list(result.keys()))


@dataclass(frozen=True)
class Band:
    picks: int
    hits: int
    mean_cost: float

    def payload(self) -> dict[str, Any]:
        share = self.hits / self.picks if self.picks else 0.0
        return {"picks": self.picks, "hits": self.hits, "hit_share": round(share, 4),
                "mean_cost": round(self.mean_cost, 4)}  # fmt: skip


@dataclass(frozen=True)
class PositionRate:
    position: str
    starter_v: float
    starter_points: float
    bands: Mapping[str, Band]
    raw: float
    rate: float

    @property
    def hits(self) -> int:
        return sum(b.hits for b in self.bands.values())

    @property
    def spent(self) -> float:
        return sum(b.picks * b.mean_cost for b in self.bands.values())

    def payload(self) -> dict[str, Any]:
        return {"starter_v": round(self.starter_v, 4), "starter_points": round(self.starter_points, 4),
                "hits": self.hits, "spent": round(self.spent, 3), "raw": round(self.raw, 4),
                "rate": round(self.rate, RATE_DIGITS),
                "bands": {name: band.payload() for name, band in self.bands.items()}}  # fmt: skip


@dataclass(frozen=True)
class RateFit:
    positions: Mapping[str, PositionRate]
    league_cost_per_point: float

    def rates(self) -> dict[str, float]:
        return {pos: round(p.rate, RATE_DIGITS) for pos, p in self.positions.items()}

    def payload(self) -> dict[str, Any]:
        return {"league_cost_per_point": round(self.league_cost_per_point, 6),
                "positions": {pos: p.payload() for pos, p in self.positions.items()}}  # fmt: skip


def starter_levels(values: pd.DataFrame) -> dict[str, float]:
    """Section 3.1: per position, the median `V` of club-season starters (each club-season's `k` largest)."""
    frame = values[values["season"].isin(STARTER_SEASONS)]
    out: dict[str, float] = {}
    for pos in POSITIONS:
        group = frame[frame["pos"] == pos].sort_values("V", ascending=False)
        top = group.groupby(["season", "team"]).head(STARTERS[pos])
        out[pos] = float(np.median(top["V"])) if len(top) else 0.0
    return out


def pick_cost(core: Core, overall: int) -> float:
    """Section 3.3: the pick's neutral weighted slot value, at least 0."""
    last = max(core.slot_value)
    surplus = core.slot_value[min(overall, last)]
    return max(0.0, sum(w * x for w, x in zip(core.neutral_weights, surplus, strict=True)))


def _bands(picks: pd.DataFrame, best: Mapping[tuple[str, int], float], level: float, core: Core) -> dict[str, Band]:
    out: dict[str, Band] = {}
    for name, rounds in BANDS:
        rows = picks[picks["round"].isin(rounds)]
        keys = zip(rows["player_id"].astype(str), rows["season"].astype(int), strict=True)
        hits = sum(best.get((pid, int(season)), 0.0) >= level for pid, season in keys)
        costs = [pick_cost(core, int(n)) for n in rows["pick"]]
        out[name] = Band(len(rows), int(hits), float(np.mean(costs)) if costs else 0.0)
    return out


def _peaks(picks: pd.DataFrame, values: pd.DataFrame) -> dict[tuple[str, int], float]:
    """Each pick's largest `V` in his first three seasons, those in the store."""
    by_key = values.groupby(["player_id", "season"])["V"].max().to_dict()
    out: dict[tuple[str, int], float] = {}
    for pid, season in zip(picks["player_id"].astype(str), picks["season"].astype(int), strict=True):
        draft = int(season)
        peaks = [by_key.get((pid, draft + k)) for k in range(HIT_SEASONS)]
        seen = [float(v) for v in peaks if v is not None]
        out[pid, draft] = max(seen) if seen else 0.0
    return out


def shrink(raw: float, hits: int) -> float:
    """Section 3.6: toward 1 in logs, 20 hits halfway."""
    if hits == 0:
        return 1.0
    clipped = min(RATE_CLIP[1], max(RATE_CLIP[0], raw))
    return float(np.exp(hits / (hits + RATE_SHRINK_HITS) * np.log(clipped)))


def fit_rates(core: Core, values: pd.DataFrame, rate_picks: pd.DataFrame) -> RateFit:
    """Section 3 from the pack's pieces, the value model's player seasons (`onfield_values`) and the rate drafts'
    picks."""
    picks = rate_picks.assign(pos=rate_picks["position"].map(lambda p: pack_position(str(p)))).dropna(subset=["pos"])
    levels = starter_levels(values)
    peaks = _peaks(picks, values)
    lines = lines_for(core.fits)
    cap = core.fits.caps[core.fits.draft_year]
    partial: dict[str, tuple[float, float, dict[str, Band]]] = {}
    for pos in POSITIONS:
        points = lines[pos].share(levels[pos]) * cap / POINT
        partial[pos] = (levels[pos], points, _bands(picks[picks["pos"] == pos], peaks, levels[pos], core))
    spent = {pos: sum(b.picks * b.mean_cost for b in bands.values()) for pos, (_, _, bands) in partial.items()}
    found = {pos: points * sum(b.hits for b in bands.values()) for pos, (_, points, bands) in partial.items()}
    league = sum(spent.values()) / sum(found.values())
    out: dict[str, PositionRate] = {}
    for pos, (level, points, bands) in partial.items():
        hits = sum(b.hits for b in bands.values())
        raw = (spent[pos] / found[pos]) / league if hits else 1.0
        out[pos] = PositionRate(pos, level, points, bands, raw, shrink(raw, hits))
    return RateFit(out, league)
