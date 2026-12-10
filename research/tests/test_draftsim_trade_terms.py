"""Lane 333 section 5: the trade terms are a `model_artifacts` row the pack carries, never code constants."""

import pytest

from research.draftsim.value.seller_fit import choose
from research.draftsim.value.trade_terms import SellerRule, TradeTerms, TradeTermsError, terms_from_fits

LANE_332_QB = 2.4006
LANE_332_WR = 0.7834
SHARE = 0.1085
FOUNDER_QB = 0.9
PREMIUM_RESULTS = {"table": {"QB": {"n": 7, "p": LANE_332_QB}, "WR": {"n": 14, "p": LANE_332_WR}}}


def test_terms_come_from_the_fits_with_the_founder_s_qb_premium_and_the_seller_rule() -> None:
    seller_fit = {"seller": {"chosen": {"rebuild_discount": 0.6, "rebuild_age": 29.0}}}
    terms = terms_from_fits(PREMIUM_RESULTS, SHARE, {"p_qb": FOUNDER_QB}, seller_fit)
    assert terms.premium_of("QB") == FOUNDER_QB
    assert terms.premium_of("WR") == LANE_332_WR
    assert terms.premium_of("TE") == 1.0
    assert terms.seller == SellerRule(0.6, 29.0)
    fields = terms.pack_fields()
    assert fields["free_agency_share"] == SHARE
    assert fields["seller_rule"] == {"rebuild_discount": 0.6, "rebuild_age": 29.0}
    assert TradeTerms.from_payload(terms.payload()).payload() == terms.payload()


def test_the_going_rate_floor_rides_with_the_seller_rule() -> None:
    """Amendment A3: the floor is part of the rule the pack carries, and out of range it fails fast."""
    seller_fit = {"seller": {"chosen": {"rebuild_discount": 0.35, "rebuild_age": 26.0}}}
    terms = terms_from_fits(PREMIUM_RESULTS, SHARE, None, seller_fit, seller_floor=0.8)
    assert terms.pack_fields()["seller_rule"] == {
        "rebuild_discount": 0.35,
        "rebuild_age": 26.0,
        "going_rate_floor": 0.8,
    }
    assert TradeTerms.from_payload(terms.payload()).seller == SellerRule(0.35, 26.0, 0.8)
    with pytest.raises(TradeTermsError):
        TradeTerms.from_payload(
            {**terms.payload(), "seller_rule": {**terms.payload()["seller_rule"], "going_rate_floor": 1.5}}
        )


def test_no_seller_rule_ships_nothing_of_it() -> None:
    terms = terms_from_fits(PREMIUM_RESULTS, SHARE, None, {"seller": {"chosen": None}})
    assert terms.seller is None
    assert "seller_rule" not in terms.pack_fields()
    assert terms.premium_of("QB") == LANE_332_QB


def test_a_malformed_payload_fails_fast() -> None:
    with pytest.raises(TradeTermsError):
        TradeTerms.from_payload({"position_premium": {"XX": 1.0}, "free_agency_share": 0.1})
    with pytest.raises(TradeTermsError):
        terms_from_fits({}, 0.1)


def _row(discount: float, age: int, qb: int, senders: int) -> dict[str, float | int]:
    return {"rebuild_discount": discount, "rebuild_age": age, "qb_senders": qb, "senders": senders}


def test_the_seller_grid_needs_five_qb_senders_then_takes_the_most_senders_nearest_one() -> None:
    grid = [_row(0.3, 26, 6, 30), _row(0.5, 28, 5, 30), _row(0.5, 30, 5, 30), _row(1.0, 31, 4, 40)]
    assert choose(grid) == SellerRule(0.5, 30.0)
    assert choose([_row(0.3, 26, 4, 30)]) is None
