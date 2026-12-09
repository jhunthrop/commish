"""THE TEAM FRAME, contracts §2, in Python: the reference the trade gate judges with (the engine is Go).

A team's gain from a trade = the weighted surplus of what it receives (a player at
`cap_number - prorated_bonus` per season, his bonus staying behind) less the weighted surplus of what
it sends (at full cap numbers), less the dead money it creates: every remaining prorated bonus of a
player it sends, in the league year. Need multiplies players' surplus, never a pick's slot value.

Round 2 (docs/research/2026-12-09-nfl-draft-value-round2-preregistration.md): a frame may carry target
values, one weighted value per overall slot of the current draft. A current pick the team receives is
then worth its target (the best available prospect to this team, need included) in place of its slot value.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from research.draftsim.value.money import POINT


@dataclass(frozen=True)
class PlayerAsset:
    player_id: str
    position: str
    worth_by_season: tuple[float, ...]
    cap_by_season: tuple[float, ...]
    bonus_by_season: tuple[float, ...]
    covered: tuple[bool, ...]
    bonus_after_horizon: float = 0.0


@dataclass(frozen=True)
class PickAsset:
    key: str
    surplus_by_season: tuple[float, ...]
    slot: int | None = None  # the overall slot, for a pick in the current draft


Asset = PlayerAsset | PickAsset


@dataclass(frozen=True)
class Frame:
    """A team's lens: season weights, position multipliers (absent = 1) and target values by slot."""

    weights: tuple[float, ...]
    need: Mapping[str, float]
    targets: Mapping[int, float] = field(default_factory=dict)

    def need_of(self, position: str) -> float:
        return self.need.get(position, 1.0)


def _player_value(frame: Frame, player: PlayerAsset, *, receiving: bool) -> float:
    need = frame.need_of(player.position)
    total = 0.0
    for s, weight in enumerate(frame.weights):
        if not player.covered[s]:
            continue
        cost = player.cap_by_season[s] - (player.bonus_by_season[s] if receiving else 0.0)
        total += weight * need * (player.worth_by_season[s] - cost / POINT)
    return total


def _value(frame: Frame, asset: Asset, *, receiving: bool) -> float:
    if isinstance(asset, PickAsset):
        if receiving and asset.slot is not None and asset.slot in frame.targets:
            return frame.targets[asset.slot]
        return sum(w * x for w, x in zip(frame.weights, asset.surplus_by_season, strict=True))
    return _player_value(frame, asset, receiving=receiving)


def dead_money(sent: Sequence[Asset]) -> float:
    """Points of prorated bonus that accelerate onto the sender's league year."""
    return sum(sum(a.bonus_by_season) + a.bonus_after_horizon for a in sent if isinstance(a, PlayerAsset)) / POINT


def frame_gain(frame: Frame, receives: Sequence[Asset], sends: Sequence[Asset]) -> float:
    gained = sum(_value(frame, a, receiving=True) for a in receives)
    lost = sum(_value(frame, a, receiving=False) for a in sends)
    return gained - lost - frame.weights[0] * dead_money(sends)


def accepts(frame: Frame, margin: float, receives: Sequence[Asset], sends: Sequence[Asset]) -> bool:
    return frame_gain(frame, receives, sends) > margin
