"""GENERAL-MANAGER PROFILES from past trades and drafts (preregistration 1.8 and amendment A1)."""

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Final

import pandas as pd

from research.draftsim.value.teams_codes import POSITIONS, pack_position

UP_SHRINK: Final = 5.0
POS_SHRINK: Final = 20.0
POS_PREF_FLOOR: Final = 0.8
POS_PREF_CEILING: Final = 1.2
MARGIN_SHRINK: Final = 5.0
MARGIN_SLOPE: Final = 0.5
POS_PREF_SHOWN: Final = 0.02


@dataclass(frozen=True)
class TradeAsset:
    """One asset moving in one trade, `gave` to `received` (nfl_trades)."""

    trade_id: str
    trade_date: date
    season: int
    gave: str
    received: str
    kind: str
    pfr_id: str | None
    pick_season: int | None
    pick_round: int | None
    pick_number: int | None
    original_team: str | None = None


@dataclass(frozen=True)
class GmProfile:
    margin: float
    trade_rate: float
    up_bias: float
    pos_pref: Mapping[str, float]

    def payload(self) -> dict[str, Any]:
        return {"margin": round(self.margin, 3), "trade_rate": round(self.trade_rate, 3),
                "up_bias": round(self.up_bias, 3), "pos_pref": dict(self.pos_pref)}  # fmt: skip


def trade_rates(assets: Sequence[TradeAsset], teams: Sequence[str]) -> dict[str, float]:
    by_team: Counter[str] = Counter()
    seasons = {a.season for a in assets}
    trades: dict[str, set[str]] = defaultdict(set)
    for asset in assets:
        trades[asset.trade_id].update((asset.gave, asset.received))
    for parties in trades.values():
        for team in parties:
            by_team[team] += 1
    per_season = {team: by_team[team] / max(1, len(seasons)) for team in teams}
    mean = sum(per_season.values()) / len(teams) if teams else 0.0
    return {team: round(per_season[team] / mean, 3) if mean > 0 else 1.0 for team in teams}


def up_biases(assets: Sequence[TradeAsset], teams: Sequence[str]) -> dict[str, float]:
    """(trade-ups minus trade-downs) over the team's same-draft pick swaps, shrunk toward 0."""
    swaps: dict[str, list[TradeAsset]] = defaultdict(list)
    for asset in assets:
        if asset.kind == "pick" and asset.pick_number is not None and asset.pick_season == asset.season:
            swaps[asset.trade_id].append(asset)
    net: Counter[str] = Counter()
    count: Counter[str] = Counter()
    for moved in swaps.values():
        parties = {a.gave for a in moved} | {a.received for a in moved}
        if len(parties) != 2 or len({a.received for a in moved}) != 2:  # noqa: PLR2004 - two sides
            continue
        best = min(moved, key=lambda a: a.pick_number or 0)
        for team in parties:
            count[team] += 1
            net[team] += 1 if best.received == team else -1
    return {team: round(net[team] / (count[team] + UP_SHRINK), 3) for team in teams}


def position_preferences(draft_picks: pd.DataFrame, teams: Sequence[str]) -> dict[str, dict[str, float]]:
    picks = draft_picks.assign(pos=draft_picks["position"].map(lambda p: pack_position(str(p)))).dropna(subset=["pos"])
    league = picks["pos"].value_counts(normalize=True).to_dict()
    out: dict[str, dict[str, float]] = {}
    for team in teams:
        own = picks[picks["team"] == team]["pos"].value_counts()
        n = float(own.sum())
        prefs: dict[str, float] = {}
        for pos in POSITIONS:
            base = float(league.get(pos, 0.0))
            if base <= 0:
                continue
            share = (float(own.get(pos, 0.0)) + POS_SHRINK * base) / (n + POS_SHRINK)
            ratio = min(POS_PREF_CEILING, max(POS_PREF_FLOOR, share / base))
            if abs(ratio - 1.0) >= POS_PREF_SHOWN:
                prefs[pos] = round(ratio, 3)
        out[team] = prefs
    return out


def margins(m0: float, overpayments: Mapping[str, Sequence[float]], teams: Sequence[str]) -> dict[str, float]:
    """`m0 + clip(-0.5 x shrunk mean overpayment, -m0/2, m0)` (amendment A1)."""
    out: dict[str, float] = {}
    for team in teams:
        losses = overpayments.get(team, ())
        shrunk = sum(losses) / (len(losses) + MARGIN_SHRINK)
        adjustment = min(m0, max(-m0 / 2, -MARGIN_SLOPE * shrunk))
        out[team] = round(m0 + adjustment, 3)
    return out


def profiles(
    m0: float,
    assets: Sequence[TradeAsset],
    draft_picks: pd.DataFrame,
    overpayments: Mapping[str, Sequence[float]],
    teams: Sequence[str],
) -> dict[str, GmProfile]:
    rates, ups = trade_rates(assets, teams), up_biases(assets, teams)
    prefs, team_margins = position_preferences(draft_picks, teams), margins(m0, overpayments, teams)
    return {team: GmProfile(team_margins[team], rates[team], ups[team], prefs[team]) for team in teams}
