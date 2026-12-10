"""Lane 328's veteran quarterback premium on hand-built fixtures: the frame scales a veteran quarterback's worth
and nothing else, each trade's multiplier solves its balance, the measurement ships the interval's lower end
rounded down and never below 1, and the trade reader keeps conditional picks and reads spent picks back."""

import math
from datetime import date

import pytest

from research.draftsim.value.frame import Frame, PickAsset, PlayerAsset, frame_gain
from research.draftsim.value.qb_premium import PricedQbTrade, has_top_pick_without_conditions, measure, shipped_premium
from research.draftsim.value.qb_trades import QbTrade, TradeItem, _gave_top_pick, _item, describe
from research.draftsim.value.results import GateRecord

WEIGHTS = (1.0, 0.5)
COVERED = (True, True)
NO_BONUS = (0.0, 0.0)
MIDDLE = 4.0
PREMIUM = 1.5


def _player(position: str, *, veteran: bool) -> PlayerAsset:
    return PlayerAsset("p", position, (40.0, 40.0), (50e6, 50e6), NO_BONUS, COVERED, veteran=veteran)


def test_the_premium_scales_only_a_veteran_quarterbacks_worth() -> None:
    frame = Frame(WEIGHTS, {}, qb_premium=2.0)
    # 1 x (80 - 50) + 0.5 x (80 - 50) = 45; without the premium -15.
    assert frame_gain(frame, [_player("QB", veteran=True)], []) == pytest.approx(45.0)
    assert frame_gain(frame, [_player("QB", veteran=False)], []) == pytest.approx(-15.0)
    assert frame_gain(frame, [_player("WR", veteran=True)], []) == pytest.approx(-15.0)


def test_the_premium_never_touches_a_pick() -> None:
    pick = PickAsset("2027:5", (10.0, 10.0), 5)
    assert frame_gain(Frame(WEIGHTS, {}, qb_premium=3.0), [pick], []) == frame_gain(Frame(WEIGHTS, {}), [pick], [])


def _trade(items: tuple[TradeItem, ...] = ()) -> QbTrade:
    return QbTrade(1, date(2022, 3, 8), "DEN", "SEA", ("Russell Wilson",), items)


@pytest.mark.parametrize(
    ("a", "b", "q"),
    [(-30.0, 15.0, 2.0), (-30.0, 0.0, math.inf), (-30.0, -5.0, math.inf), (5.0, -5.0, 0.0), (5.0, 10.0, -0.5)],
)
def test_each_trade_solves_its_balance(a: float, b: float, q: float) -> None:
    assert PricedQbTrade(_trade(), a, b, 0.0).q == q


def test_the_shipped_premium_is_the_lower_end_rounded_down_and_at_least_one() -> None:
    assert shipped_premium(2.37) == pytest.approx(2.3)
    assert shipped_premium(2.4) == pytest.approx(2.4)
    assert shipped_premium(0.77) == 1.0
    assert shipped_premium(math.inf) == 1.0


def test_the_measurement_is_the_median_with_a_bootstrap_interval() -> None:
    found = measure([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, math.inf], draws=2000)
    assert found.q_star == MIDDLE
    low, high = found.interval
    assert low <= found.q_star <= high
    assert found.shipped == shipped_premium(low)


def test_the_measurement_is_seeded() -> None:
    values = [0.8, 1.7, 2.5, 2.7, 3.3, 4.7, 0.0]
    assert measure(values, draws=500) == measure(values, draws=500)


def _row(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "gave": "DEN", "received": "SEA", "asset_kind": "pick", "asset_key": "pick:2023:1:5", "pfr_id": None,
        "player_name": None, "pick_season": 2023, "pick_round": 1, "pick_number": 5, "conditional": False,
        "gsis": None, "drafted": None, "drafted_round": None, "drafted_pick": None, "trade_date": date(2022, 3, 8),
    }  # fmt: skip
    return {**base, **overrides}


def test_a_player_drafted_after_the_trade_reads_back_as_the_pick() -> None:
    row = _row(asset_kind="player", player_name="Charles Cross", gsis="00-1", drafted=2022, drafted_round=1,
               drafted_pick=9, pick_season=None, pick_round=None, pick_number=None)  # fmt: skip
    item = _item(row)
    assert item.is_pick and item.spent
    assert (item.pick_season, item.pick_round, item.pick_number, item.original_team) == (2022, 1, 9, "DEN")
    assert describe(item) == "DEN to SEA: 2022 round 1 No. 9, spent on Charles Cross"


def test_a_player_drafted_before_the_trade_stays_a_player() -> None:
    item = _item(_row(asset_kind="player", player_name="Noah Fant", gsis="00-2", drafted=2019, drafted_round=1,
                      drafted_pick=20))  # fmt: skip
    assert not item.is_pick
    assert item.player_id == "00-2"


def test_a_conditional_pick_counts_as_recorded_and_is_marked() -> None:
    item = _item(_row(asset_key="pick:2024:1:NYJ", pick_season=2024, pick_number=None, conditional=True))
    assert item.original_team == "NYJ"
    assert _gave_top_pick([item], "DEN", 2023)
    assert describe(item) == "DEN to SEA: 2024 round 1 (NYJ) (conditional)"
    assert not has_top_pick_without_conditions(_trade((item,)))


def test_a_third_round_pick_or_a_past_draft_is_no_top_pick() -> None:
    third = _item(_row(pick_round=3))
    assert not _gave_top_pick([third], "DEN", 2022)
    assert not _gave_top_pick([_item(_row())], "DEN", 2024)


def test_the_gates_record_carries_the_premium_and_reads_old_records_as_one() -> None:
    record = GateRecord(frozenset(), 0.0, {}, qb_veteran_premium=PREMIUM)
    assert GateRecord.from_payload(record.payload()).qb_veteran_premium == PREMIUM
    old = {k: v for k, v in record.payload().items() if k != "qb_veteran_premium"}
    assert GateRecord.from_payload(old).qb_veteran_premium == 1.0
