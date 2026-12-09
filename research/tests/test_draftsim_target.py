"""Round 2's target premium on hand-built fixtures: the frame uses a target only for a current pick it
receives, and the target is the best available prospect to this team, need included, less the slot's
rookie cap."""

from types import SimpleNamespace
from typing import Any

import pytest

from research.draftsim.value import target
from research.draftsim.value.frame import Frame, PickAsset, frame_gain
from research.draftsim.value.money import POINT
from research.draftsim.value.target import BoardPlace, target_values

WEIGHTS = (1.0, 0.5)
SLOT_SURPLUS = (2.0, 2.0)
TARGET = 10.0
SLOT_WEIGHTED = 3.0
QB_WORTH = 6.0
WR_WORTH = 4.0
ROOKIE = 1.0  # points; the rookie scale is stored in dollars
QB_NEED = 0.6
WR_NEED = 1.6
EMPTY_SLOT = 3


def test_a_received_current_pick_is_worth_its_target() -> None:
    frame = Frame(WEIGHTS, {}, {7: TARGET})
    pick = PickAsset("2024:7", SLOT_SURPLUS, 7)
    assert frame_gain(frame, [pick], []) == TARGET


def test_a_sent_pick_and_a_future_pick_keep_their_slot_value() -> None:
    frame = Frame(WEIGHTS, {}, {7: TARGET})
    assert frame_gain(frame, [], [PickAsset("2024:7", SLOT_SURPLUS, 7)]) == -SLOT_WEIGHTED
    assert frame_gain(frame, [PickAsset("2025:1:BUF", SLOT_SURPLUS)], []) == SLOT_WEIGHTED


def _core() -> Any:
    fits = SimpleNamespace(cap_list=lambda: [1.0, 1.0], curve=None)
    return SimpleNamespace(fits=fits, rookie_caps=dict.fromkeys(range(1, EMPTY_SLOT + 1), (ROOKIE * POINT, 0.0)))


def test_target_is_the_best_available_to_this_team(monkeypatch: pytest.MonkeyPatch) -> None:
    worth = {("QB", 1): QB_WORTH, ("WR", 2): WR_WORTH}
    monkeypatch.setattr(target, "lines_for", lambda _fits: {})
    monkeypatch.setattr(target, "prospect_worth", lambda _c, _l, position, place, _caps: [worth[position, place], 0.0])
    board = [BoardPlace("QB", 1), BoardPlace("WR", 2)]
    values = target_values(_core(), board, (1.0, 1.0), {"QB": QB_NEED, "WR": WR_NEED})
    assert values[1] == pytest.approx(max(QB_NEED * QB_WORTH, WR_NEED * WR_WORTH) - ROOKIE)
    assert values[2] == pytest.approx(WR_NEED * WR_WORTH - ROOKIE)
    assert EMPTY_SLOT not in values
