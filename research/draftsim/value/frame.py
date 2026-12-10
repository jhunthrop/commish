"""THE TEAM FRAME, contracts §2, in Python: the reference the trade gate judges with (the engine is Go).

A team's gain from a trade = the weighted value of what it receives less the weighted value of what it sends,
less the dead money it creates: every remaining prorated bonus of a player it sends, in the league year. A
received player costs `cap_number - prorated_bonus` per season (his bonus stays behind), a sent one saves his
full cap number.

Round 3 (docs/research/2026-12-09-nfl-draft-value-round3-preregistration.md, contracts §2): a frame may carry
pick values, one weighted value per overall slot of the current draft, from the team's pick rule
(`target.pick_values`). A current pick, sent or received, is then worth that value in place of its slot value.

Lane 329 (docs/research/2026-12-10-nfl-draft-upgrade-value-preregistration.md): a frame with a `club` values a
player's on-field part as the upgrade over the club's starters at his position, the same function receiving or
holding, computed jointly per position across a trade. A frame without one is the reference as it stood before
(need multiplies a player's surplus), what the trade gate compares against.

Lane 332 (docs/research/2026-12-10-nfl-draft-contract-worth-preregistration.md section 4): under the rule, worth
is the player's trade worth (a veteran's contract-blended worth), every holding at a position is multiplied by
its premium `p[pos]` (so the upgrade is `p x U`), and a club sending a player saves his draft-year cap number at
the free-agency share only, later seasons in full.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final

from research.draftsim.value.money import POINT
from research.draftsim.value.teams_codes import STARTERS

Holdings = Mapping[str, Mapping[str, tuple[float, ...]]]  # position to player id to held worth by season
_NO_HOLDINGS: Final[Holdings] = MappingProxyType({})


@dataclass(frozen=True)
class PlayerAsset:
    player_id: str
    position: str
    worth_by_season: tuple[float, ...]
    cap_by_season: tuple[float, ...]
    bonus_by_season: tuple[float, ...]
    covered: tuple[bool, ...]
    bonus_after_horizon: float = 0.0
    # His re-sign rights (contracts §2, Lane 319): the chance, the new deal's APY in dollars and the horizon
    # season indices it counts in. The trade gate's past packs carry none.
    resign_probability: float = 0.0
    resign_apy: float = 0.0
    resign_seasons: tuple[int, ...] = ()
    # Lane 332: a veteran's contract-blended worth, what the upgrade rule reads; None reads `worth_by_season`.
    trade_worth_by_season: tuple[float, ...] | None = None

    @property
    def trade_worth(self) -> tuple[float, ...]:
        return self.trade_worth_by_season if self.trade_worth_by_season is not None else self.worth_by_season

    def on_field(self) -> tuple[float, ...]:
        """His trade worth in the seasons his deal covers, not a void year: what he adds to a club's holdings."""
        return tuple(w if c else 0.0 for w, c in zip(self.trade_worth, self.covered, strict=True))


@dataclass(frozen=True)
class PickAsset:
    key: str
    surplus_by_season: tuple[float, ...]
    slot: int | None = None  # the overall slot, for a pick in the current draft


Asset = PlayerAsset | PickAsset


@dataclass(frozen=True)
class Club:
    """What a frame's club holds by position (Lane 329 rule 2.1), the position premiums `p[pos]` its holdings are
    multiplied by (Lane 332 section 3, absent 1) and the share of a draft-year cap number it saves by sending a
    player (`free_agency_share`, 1 for none)."""

    holdings: Holdings = _NO_HOLDINGS
    premiums: Mapping[str, float] = field(default_factory=dict)
    free_agency_share: float = 1.0

    def premium_of(self, position: str) -> float:
        return self.premiums.get(position, 1.0)

    def at(self, position: str) -> Mapping[str, tuple[float, ...]]:
        return self.holdings.get(position, {})


@dataclass(frozen=True)
class Frame:
    """A team's lens: season weights, position multipliers (absent = 1), current pick values by slot and, under
    the upgrade rule, its club."""

    weights: tuple[float, ...]
    need: Mapping[str, float]
    pick_values: Mapping[int, float] = field(default_factory=dict)
    club: Club | None = None

    def need_of(self, position: str) -> float:
        return self.need.get(position, 1.0)


def starters_total(values: Sequence[float], position: str) -> float:
    """The sum of the position's starter slots' largest values."""
    return sum(sorted(values, reverse=True)[: STARTERS[position]])


def upgrade(
    holdings: Mapping[str, tuple[float, ...]], position: str, player_id: str, worth: Sequence[float]
) -> list[float]:
    """Rule 2.2: per season, the starters' total with him less without him, the holdings read without him."""
    others = [v for pid, v in holdings.items() if pid != player_id]
    out: list[float] = []
    for s, w in enumerate(worth):
        column = [v[s] for v in others]
        out.append(starters_total([*column, w], position) - starters_total(column, position))
    return out


def _legacy_player_value(frame: Frame, player: PlayerAsset, *, receiving: bool) -> float:
    need = frame.need_of(player.position)
    total = 0.0
    for s, weight in enumerate(frame.weights):
        if not player.covered[s]:
            continue
        cost = player.cap_by_season[s] - (player.bonus_by_season[s] if receiving else 0.0)
        total += weight * need * (player.worth_by_season[s] - cost / POINT)
    return total


def _cost(frame: Frame, player: PlayerAsset, *, receiving: bool) -> float:
    """His weighted cap cost over every season his deal carries a line, void years included. A club holding him
    saves his draft-year (season 0) cap number at its club's free-agency share only (Lane 332 section 4)."""
    saved_now = 1.0 if receiving or frame.club is None else frame.club.free_agency_share
    return sum(
        weight * (saved_now if s == 0 else 1.0) * (cap - (bonus if receiving else 0.0)) / POINT
        for s, (weight, cap, bonus) in enumerate(
            zip(frame.weights, player.cap_by_season, player.bonus_by_season, strict=True)
        )
    )


def resign_value(frame: Frame, club: Club, player: PlayerAsset) -> float:
    """Rule 2.3's re-sign value: in each re-sign season, chance x max(0, p x upgrade - the new deal's APY)."""
    if player.resign_probability <= 0 or not player.resign_seasons:
        return 0.0
    ups = upgrade(club.at(player.position), player.position, player.player_id, player.trade_worth)
    rate, apy = club.premium_of(player.position), player.resign_apy / POINT
    return sum(
        frame.weights[s] * player.resign_probability * max(0.0, rate * ups[s] - apy) for s in player.resign_seasons
    )


def onfield_gain(
    club: Club, weights: Sequence[float], receives: Sequence[PlayerAsset], sends: Sequence[PlayerAsset]
) -> float:
    """Rule 2.2's joint on-field gain: per position, the starters' total after the trade less before, times the
    position's premium `p[pos]`. A player sent counts at his contract seasons only (his re-sign seasons are his rights), added first
    when the club does not hold him (the neutral club)."""
    total = 0.0
    for position in sorted({p.position for p in (*receives, *sends)}):
        before = dict(club.at(position))
        sent = [p for p in sends if p.position == position]
        for player in sent:
            before[player.player_id] = player.on_field()
        gone = {p.player_id for p in sent}
        after = [v for pid, v in before.items() if pid not in gone]
        after += [p.on_field() for p in receives if p.position == position]
        rate = club.premium_of(position)
        for s, weight in enumerate(weights):
            change = starters_total([v[s] for v in after], position) - starters_total(
                [v[s] for v in before.values()], position
            )
            total += weight * rate * change
    return total


def _pick_value(frame: Frame, asset: PickAsset) -> float:
    if asset.slot is not None and asset.slot in frame.pick_values:
        return frame.pick_values[asset.slot]
    return sum(w * x for w, x in zip(frame.weights, asset.surplus_by_season, strict=True))


def _value(frame: Frame, asset: Asset, *, receiving: bool) -> float:
    if isinstance(asset, PickAsset):
        return _pick_value(frame, asset)
    if frame.club is None:
        return _legacy_player_value(frame, asset, receiving=receiving)
    sign = 1.0 if receiving else -1.0
    onfield = onfield_gain(frame.club, frame.weights, [asset] if receiving else [], [] if receiving else [asset])
    return sign * onfield - _cost(frame, asset, receiving=receiving) + resign_value(frame, frame.club, asset)


def asset_value(frame: Frame, asset: Asset, *, receiving: bool) -> float:
    """One asset's value to a club receiving it (or holding it, `receiving` False)."""
    return _value(frame, asset, receiving=receiving)


def dead_money(sent: Sequence[Asset]) -> float:
    """Points of prorated bonus that accelerate onto the sender's league year."""
    return sum(sum(a.bonus_by_season) + a.bonus_after_horizon for a in sent if isinstance(a, PlayerAsset)) / POINT


def frame_gain(frame: Frame, receives: Sequence[Asset], sends: Sequence[Asset]) -> float:
    dead = frame.weights[0] * dead_money(sends)
    if frame.club is None:
        gained = sum(_value(frame, a, receiving=True) for a in receives)
        lost = sum(_value(frame, a, receiving=False) for a in sends)
        return gained - lost - dead
    club = frame.club
    players_in = [a for a in receives if isinstance(a, PlayerAsset)]
    players_out = [a for a in sends if isinstance(a, PlayerAsset)]
    picks = sum(_pick_value(frame, a) for a in receives if isinstance(a, PickAsset)) - sum(
        _pick_value(frame, a) for a in sends if isinstance(a, PickAsset)
    )
    costs = sum(_cost(frame, p, receiving=False) for p in players_out) - sum(
        _cost(frame, p, receiving=True) for p in players_in
    )
    rights = sum(resign_value(frame, club, p) for p in players_in) - sum(
        resign_value(frame, club, p) for p in players_out
    )
    return onfield_gain(club, frame.weights, players_in, players_out) + picks + costs + rights - dead


def accepts(frame: Frame, margin: float, receives: Sequence[Asset], sends: Sequence[Asset]) -> bool:
    return frame_gain(frame, receives, sends) > margin
