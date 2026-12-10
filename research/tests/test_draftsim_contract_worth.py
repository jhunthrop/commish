"""Lane 332: a veteran's contract worth (section 2) and the position premium's solve and shrink (section 3)."""

import pytest

from research.draftsim.value.contract_worth import age_ratios, blend, contract_worth, market_read
from research.draftsim.value.premium import PREMIUM_MAX, shrunk_premium, solve_premium
from research.draftsim.value.projection import RidgeFit

# V[t] = V[t-1] - 0.1 x max(0, age - 27): the age curve alone, on raw features.
AGEING = RidgeFit((0.0,) * 7, (1.0,) * 7, (1.0, 0.0, 0.0, -0.1, 0.0, 0.0, 0.0), 0.0, 1)
YOUTH = RidgeFit((0.0,) * 7, (1.0,) * 7, (1.0, 0.0, 0.0, 0.1, 0.0, 0.0, 0.0), 0.0, 1)
NOTHING = RidgeFit((0.0,) * 7, (1.0,) * 7, (0.0,) * 7, 0.0, 1)


def test_market_read_is_the_signing_share_at_each_season_cap() -> None:
    assert market_read(20e6, 200e6, [300e6, 330e6]) == pytest.approx([30.0, 33.0])


def test_age_is_the_projection_at_his_age_over_his_signing_age() -> None:
    # Signed at 25 (f = 1), 29 now (0.8) and 30 next season (0.7).
    assert age_ratios(AGEING, 1.0, 29.0, 4, 2) == pytest.approx([0.8, 0.7])


def test_age_never_raises_the_read_and_falls_back_to_one() -> None:
    assert age_ratios(YOUTH, 1.0, 29.0, 4, 2) == [1.0, 1.0]
    assert age_ratios(NOTHING, 1.0, 29.0, 4, 2) == [1.0, 1.0]
    assert age_ratios(None, 1.0, 29.0, 4, 2) == [1.0, 1.0]
    assert age_ratios(AGEING, 1.0, None, 4, 2) == [1.0, 1.0]


def test_blend_weights_the_contract_three_quarters() -> None:
    assert blend([30.0], [0.8], [10.0]) == (20.5,)


def test_contract_worth_keeps_model_worth_without_a_signing_cap() -> None:
    kwargs = {"year_signed": 2023, "draft_year": 2027, "caps": [300e6], "model": (10.0,), "fit": AGEING,
              "level": 1.0, "age_now": 29.0}  # fmt: skip
    assert contract_worth(apy=20e6, signing_caps={}, **kwargs) == (10.0,)  # type: ignore[arg-type]
    assert contract_worth(apy=0.0, signing_caps={2023: 200e6}, **kwargs) == (10.0,)  # type: ignore[arg-type]
    assert contract_worth(apy=20e6, signing_caps={2023: 200e6}, **kwargs) == (0.75 * 30 * 0.8 + 2.5,)  # type: ignore[arg-type]


def test_premium_is_the_first_grid_value_that_zeroes_the_balance() -> None:
    assert solve_premium(lambda p: 10 * p - 25) == pytest.approx(2.5)
    assert solve_premium(lambda p: 5 - p) == 0.0
    assert solve_premium(lambda p: -1.0 - p) == PREMIUM_MAX


def test_premium_shrinks_toward_one_and_needs_three_trades() -> None:
    assert shrunk_premium([2.0, 3.0, 4.0]) == pytest.approx(1.0 + 2.0 * 3 / 8)
    assert shrunk_premium([5.0, 5.0]) == 1.0
