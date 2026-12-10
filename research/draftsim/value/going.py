"""THE GOING RATE (Lane 333 amendment A3, a founder ruling after the gates were read;
docs/research/2026-12-10-nfl-draft-qb-prices-preregistration.md): the reference for the engine's going.go.

A player's neutral value is what a club that needs him pays: the mean of his receiving value over the
`GOING_RATE_CLUBS` clubs it is largest for, his own club excluded, each club read at its holdings in the neutral season
weights. Picks keep their neutral value. One number is the trade screen's points, the neutral balance and the
neutral shortfall: a club's neutral gain is the neutral values it receives less those it sends, less the dead money
its sent players leave in the league year.
"""

from collections.abc import Mapping, Sequence
from typing import Final

from research.draftsim.value.frame import Asset, Club, Frame, PlayerAsset, asset_value, dead_money

GOING_RATE_CLUBS: Final = 5


def going_rate(clubs: Mapping[str, Club], weights: Sequence[float], player: PlayerAsset, own_team: str) -> float:
    """His mean receiving value over the clubs, other than `own_team`, it is largest for, in `weights`."""
    values = sorted(
        (
            asset_value(Frame(tuple(weights), {}, club=club), player, receiving=True)
            for team, club in clubs.items()
            if team != own_team
        ),
        reverse=True,
    )[:GOING_RATE_CLUBS]
    return sum(values) / len(values) if values else 0.0


def neutral_value(neutral: Frame, rates: Mapping[str, float], asset: Asset) -> float:
    """A player's going rate (from `rates`, by player id), a pick's value in the neutral frame."""
    if isinstance(asset, PlayerAsset):
        return rates[asset.player_id]
    return asset_value(neutral, asset, receiving=True)


def neutral_gain(
    neutral: Frame, rates: Mapping[str, float], receives: Sequence[Asset], sends: Sequence[Asset]
) -> float:
    """A club's neutral gain: the neutral values in less out, less its sent players' dead money in the league year."""
    gained = sum(neutral_value(neutral, rates, a) for a in receives)
    lost = sum(neutral_value(neutral, rates, a) for a in sends)
    return gained - lost - neutral.weights[0] * dead_money(sends)
