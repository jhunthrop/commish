"""CONTRACT WORTH FOR VETERANS (Lane 332, docs/research/2026-12-10-nfl-draft-contract-worth-preregistration.md
section 2).

The contract is the read on quality: a veteran's market read `m[s] = APY / cap[year_signed] x cap[s]`, aged by
the projection ridge's age curve with `V` held at his level, blended with the model's worth,
`worth[s] = a x m[s] x age[s] + (1 - a) x model_worth[s]`. Rookie deals keep model worth. The result is the
pack's `trade_worth_by_season`, read only by the trade valuation.
"""

from collections.abc import Mapping, Sequence
from typing import Final

import numpy as np

from research.draftsim.value.money import POINT
from research.draftsim.value.projection import RidgeFit, feature_matrix

CONTRACT_WEIGHT: Final = 0.75
WORTH_DIGITS: Final = 3


def level_value(fit: RidgeFit, level: float, age: float) -> float:
    """The ridge's one-season projection with the last three seasons all at `level`, floored at 0."""
    row = feature_matrix(np.array([level]), np.array([level]), np.array([level]), np.array([age]))
    return max(0.0, float(fit.predict(row)[0]))


def age_ratios(
    fit: RidgeFit | None, level: float, age_now: float | None, years_since_signing: int, n: int
) -> list[float]:
    """`age[s]` for the `n` horizon seasons: projected `V` at his age in season `s` over `V` at his signing age,
    `V` held at `level`, clipped to [0, 1]; 1 everywhere when his age or the ridge is unknown or the signing-age
    projection is not positive (section 2.2 and its named adjustments)."""
    if fit is None or age_now is None:
        return [1.0] * n
    base = level_value(fit, level, age_now - years_since_signing)
    if base <= 0:
        return [1.0] * n
    return [min(1.0, max(0.0, level_value(fit, level, age_now + s) / base)) for s in range(n)]


def market_read(apy: float, cap_signed: float, caps: Sequence[float]) -> list[float]:
    """`m[s]` in points: his APY's share of the cap the year he signed, at each season's cap."""
    share = apy / cap_signed
    return [share * cap / POINT for cap in caps]


def blend(market: Sequence[float], ages: Sequence[float], model: Sequence[float]) -> tuple[float, ...]:
    """Section 2.3: `a x m x age + (1 - a) x model`, rounded as the pack's worth is."""
    return tuple(
        round(CONTRACT_WEIGHT * m * g + (1 - CONTRACT_WEIGHT) * w, WORTH_DIGITS)
        for m, g, w in zip(market, ages, model, strict=True)
    )


def contract_worth(  # noqa: PLR0913 - the contract's terms and the reads that age it
    *,
    apy: float,
    year_signed: int,
    draft_year: int,
    signing_caps: Mapping[int, float],
    caps: Sequence[float],
    model: Sequence[float],
    fit: RidgeFit | None,
    level: float,
    age_now: float | None,
) -> tuple[float, ...]:
    """A veteran's trade worth by season; his model worth when his signing year's cap is unknown or his APY is
    not positive."""
    cap_signed = signing_caps.get(year_signed)
    if cap_signed is None or cap_signed <= 0 or apy <= 0:
        return tuple(model)
    ages = age_ratios(fit, level, age_now, draft_year - year_signed, len(caps))
    return blend(market_read(apy, cap_signed, caps), ages, model)
