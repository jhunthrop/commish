"""A CURRENT PICK VALUED AT ITS PICK (round 3, docs/research/2026-12-09-nfl-draft-value-round3-preregistration.md;
contracts §2).

At overall slot s a team's pick rule (design §8.1 without noise) takes, among the prospects placed at s or
later, the one with the highest `need[pos] x W(p)`, where W(p) is the team's weighted worth of the prospect
over the rookie deal's four seasons; a tie goes to the better board place. The pick is worth that prospect's
weighted surplus over the slot's rookie scale across the same four seasons, need not multiplying it, sent or
received alike. Worth is in points (1 point = $1M, `POINT`), the rookie scale in dollars.

Within a position need is constant, so the rule's choice at s is, per position, the best W placed at s or
later (a suffix maximum keeping the earlier place on ties), then the best of those across positions.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from research.draftsim.value.build import Core, lines_for
from research.draftsim.value.frame import Frame
from research.draftsim.value.money import POINT
from research.draftsim.value.prospects import ROOKIE_DEAL_SEASONS, prospect_worth


@dataclass(frozen=True)
class BoardPlace:
    position: str
    place: int


@dataclass(frozen=True)
class Choice:
    """The best prospect of a position available at a slot: his weighted worth and board place."""

    worth: float
    place: int


def _weighted(weights: Sequence[float], values: Sequence[float]) -> float:
    return sum(w * v for w, v in zip(weights, values, strict=True))


def best_from(
    core: Core, board: Sequence[BoardPlace], weights: Sequence[float], last_slot: int
) -> dict[str, list[Choice | None]]:
    """Per position, at each slot 1..last_slot (index slot - 1), the best prospect placed there or later."""
    caps = core.fits.cap_list()
    lines = lines_for(core.fits)
    columns: dict[str, list[Choice | None]] = {}
    for entry in sorted(board, key=lambda e: e.place):
        worth = prospect_worth(core.fits.curve, lines, entry.position, entry.place, caps)[:ROOKIE_DEAL_SEASONS]
        column = columns.setdefault(entry.position, [None] * (last_slot + 1))
        index = min(entry.place, last_slot + 1) - 1
        held = column[index]
        if held is None or _weighted(weights, worth) > held.worth:
            column[index] = Choice(_weighted(weights, worth), entry.place)
    for column in columns.values():
        for index in range(len(column) - 2, -1, -1):
            here, later = column[index], column[index + 1]
            if here is None or (later is not None and later.worth > here.worth):
                column[index] = later
    return columns


def pick_values(
    core: Core, board: Sequence[BoardPlace], weights: Sequence[float], need: Mapping[str, float]
) -> dict[int, float]:
    """Overall slot to the team's weighted value of that pick; a slot with nobody available is left out (the
    pick keeps its slot value)."""
    last_slot = max(core.rookie_caps)
    rookie_weights = weights[:ROOKIE_DEAL_SEASONS]
    columns = best_from(core, board, rookie_weights, last_slot)
    out: dict[int, float] = {}
    for slot in range(1, last_slot + 1):
        available = [
            (need.get(pos, 1.0) * c.worth, -c.place, c) for pos, col in columns.items() if (c := col[slot - 1])
        ]
        if not available:
            continue
        chosen = max(available, key=lambda item: (item[0], item[1]))[2]
        rookie = _weighted(rookie_weights, core.rookie_caps[slot][:ROOKIE_DEAL_SEASONS]) / POINT
        out[slot] = chosen.worth - rookie
    return out


def team_frames(core: Core, board: Sequence[BoardPlace] | None, qb_premium: float = 1.0) -> dict[str, Frame]:
    """Each team's frame; with a board, its current picks valued by its pick rule, without one, round 1's frame.
    `qb_premium` is Lane 328's veteran quarterback premium (1 = none)."""
    frames: dict[str, Frame] = {}
    for team, pieces in core.teams.items():
        picks = pick_values(core, board, pieces.weights, pieces.need) if board else {}
        frames[team] = Frame(pieces.weights, pieces.need, picks, qb_premium)
    return frames
