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

Lane 333 (docs/research/2026-12-10-nfl-draft-qb-prices-preregistration.md sections 2 and 4): the premium multiplies
each holding in its veteran seasons only (a rookie season, and every season of a player without a veteran contract,
reads at 1), before the starters are summed: a club's holdings are carried premium-scaled. A rebuild club reads a
veteran it sends, aged at least the seller rule's age, at the rule's discount in every season past the first.

Lane 333 amendment A3 (a founder ruling after the gates were read): a rebuild club never holds such a veteran below
the rule's `going_rate_floor` times his going rate (`going.going_rate`).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final

from research.draftsim.value.money import POINT
from research.draftsim.value.teams_codes import STARTERS
from research.draftsim.value.trade_terms import SellerRule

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
    # Lane 333: which seasons read as a veteran's (None: every season, when he carries trade worth) and his age at
    # the pack's first season (the seller rule's test; None never qualifies).
    veteran_by_season: tuple[bool, ...] | None = None
    age: float | None = None

    @property
    def trade_worth(self) -> tuple[float, ...]:
        return self.trade_worth_by_season if self.trade_worth_by_season is not None else self.worth_by_season

    def premium_worth(self, premium: float) -> tuple[float, ...]:
        """His trade worth with the premium in his veteran seasons (Lane 333 section 2)."""
        veteran = veteran_seasons(self.trade_worth_by_season, self.veteran_by_season)
        return premium_scaled(self.trade_worth, veteran, premium)

    def on_field(self, premium: float) -> tuple[float, ...]:
        """His premium-scaled worth in the seasons his deal covers, not a void year: what he adds to a club."""
        return tuple(w if c else 0.0 for w, c in zip(self.premium_worth(premium), self.covered, strict=True))


def veteran_seasons(trade_worth: Sequence[float] | None, flags: Sequence[bool] | None) -> tuple[bool, ...] | None:
    """Which seasons read as a veteran's: none without trade worth, every one without flags (Lane 333)."""
    if trade_worth is None:
        return None
    return tuple(flags) if flags is not None else (True,) * len(trade_worth)


def premium_scaled(worth: Sequence[float], veteran: Sequence[bool] | None, premium: float) -> tuple[float, ...]:
    """`p x worth` in a veteran season, worth in a rookie season."""
    if veteran is None:
        return tuple(worth)
    return tuple(premium * w if v else w for w, v in zip(worth, veteran, strict=True))


@dataclass(frozen=True)
class PickAsset:
    key: str
    surplus_by_season: tuple[float, ...]
    slot: int | None = None  # the overall slot, for a pick in the current draft


Asset = PlayerAsset | PickAsset


@dataclass(frozen=True)
class Club:
    """What a frame's club holds by position (Lane 329 rule 2.1), premium-scaled (Lane 333 section 2), the position
    premiums `p[pos]` a player it reads is scaled by (Lane 332 section 3, absent 1), the share of a draft-year cap
    number it saves by sending a player (`free_agency_share`, 1 for none) and, for a rebuild club, the seller rule
    it reads the veterans it sends with (Lane 333 section 4; None for any other club)."""

    holdings: Holdings = _NO_HOLDINGS
    premiums: Mapping[str, float] = field(default_factory=dict)
    free_agency_share: float = 1.0
    seller: SellerRule | None = None
    # Amendment A3: the going rates (`going.going_rate`) of the players the seller rule reads, by player id.
    going_rates: Mapping[str, float] = field(default_factory=dict)

    def premium_of(self, position: str) -> float:
        return self.premiums.get(position, 1.0)

    def seller_reads(self, player: PlayerAsset) -> bool:
        """Whether the seller rule reads him: a rebuild club's and a veteran at least the rule's age."""
        rule = self.seller
        return (
            rule is not None
            and player.trade_worth_by_season is not None
            and player.age is not None
            and player.age >= rule.rebuild_age
        )

    def sent_worth(self, player: PlayerAsset, worth: Sequence[float]) -> tuple[float, ...]:
        """A player it sends, read by the seller rule: `worth` past the first season times the discount when he
        is a veteran old enough."""
        if self.seller is None or not self.seller_reads(player):
            return tuple(worth)
        discount = self.seller.rebuild_discount
        return tuple(w if s == 0 else w * discount for s, w in enumerate(worth))

    def floor_lift(self, player: PlayerAsset, held: float) -> float:
        """Amendment A3: what lifts a holding value `held` the seller rule reads to the rule's floor times his going
        rate; 0 when it is already there or there is no floor."""
        rule = self.seller
        if rule is None or not rule.going_rate_floor or not self.seller_reads(player):
            return 0.0
        if player.player_id not in self.going_rates:
            raise KeyError(f"no going rate for {player.player_id}, a veteran the seller rule reads")
        return max(0.0, rule.going_rate_floor * self.going_rates[player.player_id] - held)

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


def resign_value(frame: Frame, club: Club, player: PlayerAsset, *, sending: bool = False) -> float:
    """Rule 2.3's re-sign value: in each re-sign season, chance x max(0, upgrade - the new deal's APY), the upgrade
    read on premium-scaled worth (Lane 333), the seller rule's discount on a player the club sends."""
    if player.resign_probability <= 0 or not player.resign_seasons:
        return 0.0
    worth = player.premium_worth(club.premium_of(player.position))
    if sending:
        worth = club.sent_worth(player, worth)
    ups = upgrade(club.at(player.position), player.position, player.player_id, worth)
    apy = player.resign_apy / POINT
    return sum(frame.weights[s] * player.resign_probability * max(0.0, ups[s] - apy) for s in player.resign_seasons)


def onfield_gain(
    club: Club, weights: Sequence[float], receives: Sequence[PlayerAsset], sends: Sequence[PlayerAsset]
) -> float:
    """Rule 2.2's joint on-field gain: per position, the premium-scaled starters' total after the trade less before.
    A player sent counts at his contract seasons only (his re-sign seasons are his rights), read by the club's seller
    rule, and is added first when the club does not hold him (the neutral club)."""
    total = 0.0
    for position in sorted({p.position for p in (*receives, *sends)}):
        rate = club.premium_of(position)
        before = dict(club.at(position))
        sent = [p for p in sends if p.position == position]
        for player in sent:
            before[player.player_id] = club.sent_worth(player, player.on_field(rate))
        gone = {p.player_id for p in sent}
        after = [v for pid, v in before.items() if pid not in gone]
        after += [p.on_field(rate) for p in receives if p.position == position]
        for s, weight in enumerate(weights):
            change = starters_total([v[s] for v in after], position) - starters_total(
                [v[s] for v in before.values()], position
            )
            total += weight * change
    return total


def _pick_value(frame: Frame, asset: PickAsset) -> float:
    if asset.slot is not None and asset.slot in frame.pick_values:
        return frame.pick_values[asset.slot]
    return sum(w * x for w, x in zip(frame.weights, asset.surplus_by_season, strict=True))


def _rule_value(frame: Frame, club: Club, player: PlayerAsset, *, receiving: bool) -> float:
    """A player's value under the rule before the seller rule's floor."""
    sign = 1.0 if receiving else -1.0
    onfield = onfield_gain(club, frame.weights, [player] if receiving else [], [] if receiving else [player])
    rights = resign_value(frame, club, player, sending=not receiving)
    return sign * onfield - _cost(frame, player, receiving=receiving) + rights


def _value(frame: Frame, asset: Asset, *, receiving: bool) -> float:
    if isinstance(asset, PickAsset):
        return _pick_value(frame, asset)
    if frame.club is None:
        return _legacy_player_value(frame, asset, receiving=receiving)
    value = _rule_value(frame, frame.club, asset, receiving=receiving)
    return value if receiving else value + frame.club.floor_lift(asset, value)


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
        resign_value(frame, club, p, sending=True) for p in players_out
    )
    floors = sum(
        club.floor_lift(p, _rule_value(frame, club, p, receiving=False)) for p in players_out if club.seller_reads(p)
    )
    return onfield_gain(club, frame.weights, players_in, players_out) + picks + costs + rights - dead - floors


def accepts(frame: Frame, margin: float, receives: Sequence[Asset], sends: Sequence[Asset]) -> bool:
    return frame_gain(frame, receives, sends) > margin
