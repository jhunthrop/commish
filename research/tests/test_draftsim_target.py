"""Round 3's pick rule on hand-built fixtures: a current pick, sent or received, is worth the prospect the
team's pick rule takes at its slot (highest worth x need among those placed at the slot or later, ties to
the better place), his surplus over the slot's rookie scale over four seasons, need not multiplying it."""

from types import SimpleNamespace
from typing import Any

import pytest

from research.draftsim.value import target
from research.draftsim.value.frame import Frame, PickAsset, frame_gain
from research.draftsim.value.money import POINT
from research.draftsim.value.target import BoardPlace, pick_values

WEIGHTS = (1.0, 0.5)
SLOT_SURPLUS = (2.0, 2.0)
PICK_VALUE = 10.0
SLOT_WEIGHTED = 3.0
QB_WORTH = 6.0
WR_WORTH = 4.0
FIFTH_SEASON_WORTH = 100.0
ROOKIE = 1.0  # points; the rookie scale is stored in dollars
QB_NEED = 0.6
WR_NEED = 1.6
EMPTY_SLOT = 3
HORIZON = 5


def test_a_current_pick_is_worth_its_pick_both_ways() -> None:
    frame = Frame(WEIGHTS, {}, {7: PICK_VALUE})
    pick = PickAsset("2024:7", SLOT_SURPLUS, 7)
    assert frame_gain(frame, [pick], []) == PICK_VALUE
    assert frame_gain(frame, [], [pick]) == -PICK_VALUE


def test_a_future_pick_keeps_its_slot_value() -> None:
    frame = Frame(WEIGHTS, {}, {7: PICK_VALUE})
    assert frame_gain(frame, [PickAsset("2025:1:BUF", SLOT_SURPLUS)], []) == SLOT_WEIGHTED


def _core() -> Any:
    fits = SimpleNamespace(cap_list=lambda: [1.0] * HORIZON, curve=None)
    rookie = (ROOKIE * POINT, 0.0, 0.0, 0.0, 0.0)
    return SimpleNamespace(fits=fits, rookie_caps=dict.fromkeys(range(1, EMPTY_SLOT + 1), rookie))


def _worth(table: dict[tuple[str, int], float], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(target, "lines_for", lambda _fits: {})
    monkeypatch.setattr(
        target,
        "prospect_worth",
        lambda _c, _l, position, place, _caps: [table[position, place], 0.0, 0.0, 0.0, FIFTH_SEASON_WORTH],
    )


def test_need_chooses_the_prospect_but_does_not_scale_the_value(monkeypatch: pytest.MonkeyPatch) -> None:
    _worth({("QB", 1): QB_WORTH, ("WR", 2): WR_WORTH}, monkeypatch)
    board = [BoardPlace("QB", 1), BoardPlace("WR", 2)]
    values = pick_values(_core(), board, (1.0,) * HORIZON, {"QB": QB_NEED, "WR": WR_NEED})
    # WR: 1.6 x 4 = 6.4 beats QB: 0.6 x 6 = 3.6, and his value is his own surplus, the fifth season left out.
    assert values[1] == pytest.approx(WR_WORTH - ROOKIE)
    assert values[2] == pytest.approx(WR_WORTH - ROOKIE)
    assert EMPTY_SLOT not in values


def test_a_tie_goes_to_the_better_board_place(monkeypatch: pytest.MonkeyPatch) -> None:
    _worth({("QB", 2): WR_WORTH, ("WR", 1): WR_WORTH}, monkeypatch)
    board = [BoardPlace("QB", 2), BoardPlace("WR", 1)]
    columns = target.best_from(_core(), board, (1.0,) * 4, EMPTY_SLOT)
    values = pick_values(_core(), board, (1.0,) * HORIZON, {})
    assert values[1] == pytest.approx(WR_WORTH - ROOKIE)
    assert columns["WR"][0] == target.Choice(WR_WORTH, 1)
