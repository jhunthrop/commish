"""THE TARGET PREMIUM (round 2, docs/research/2026-12-09-nfl-draft-value-round2-preregistration.md §1).

A current pick a team receives is worth, to that team, the best weighted surplus over the prospects it
expects available at the slot: every prospect whose board place is the slot or later. For a prospect p at
slot s the surplus by season is `need[pos(p)] x worth_k(p) - rookie_cap_k(s)`. Need is constant within a
position and the rookie cap does not depend on p, so the maximum is, per position, the need times the best
weighted worth placed at s or later (a suffix maximum), less the slot's weighted rookie cap. Worth is in points
(1 point = $1M, `POINT`), the rookie scale in dollars.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from research.draftsim.value.build import Core, lines_for
from research.draftsim.value.frame import Frame
from research.draftsim.value.money import POINT
from research.draftsim.value.prospects import prospect_worth


@dataclass(frozen=True)
class BoardPlace:
    position: str
    place: int


def _weighted(weights: Sequence[float], values: Sequence[float]) -> float:
    return sum(w * v for w, v in zip(weights, values, strict=True))


def best_worth_from(
    core: Core, board: Sequence[BoardPlace], weights: Sequence[float], last_slot: int
) -> dict[str, list[float]]:
    """Per position, at each slot 1..last_slot (index slot - 1), the best weighted worth placed there or later;
    a position with no such prospect has no entry at that slot (minus infinity)."""
    caps = core.fits.cap_list()
    lines = lines_for(core.fits)
    best: dict[str, list[float]] = {}
    for entry in board:
        worth = _weighted(weights, prospect_worth(core.fits.curve, lines, entry.position, entry.place, caps))
        column = best.setdefault(entry.position, [float("-inf")] * (last_slot + 1))
        index = min(entry.place, last_slot + 1) - 1
        column[index] = max(column[index], worth)
    for column in best.values():
        for index in range(len(column) - 2, -1, -1):
            column[index] = max(column[index], column[index + 1])
    return best


def target_values(
    core: Core, board: Sequence[BoardPlace], weights: Sequence[float], need: Mapping[str, float]
) -> dict[int, float]:
    """Overall slot to the team's weighted value of receiving that pick; slots with nobody available are left
    out (the pick keeps its slot value)."""
    last_slot = max(core.rookie_caps)
    best = best_worth_from(core, board, weights, last_slot)
    out: dict[int, float] = {}
    for slot in range(1, last_slot + 1):
        candidates = [need.get(pos, 1.0) * column[slot - 1] for pos, column in best.items()]
        top = max(candidates, default=float("-inf"))
        if top != float("-inf"):
            out[slot] = top - _weighted(weights, core.rookie_caps[slot]) / POINT
    return out


def team_frames(core: Core, board: Sequence[BoardPlace] | None) -> dict[str, Frame]:
    """Each team's frame; with a board, carrying its target values (round 2), without one, round 1's frame."""
    frames: dict[str, Frame] = {}
    for team, pieces in core.teams.items():
        targets = target_values(core, board, pieces.weights, pieces.need) if board else {}
        frames[team] = Frame(pieces.weights, pieces.need, targets)
    return frames
