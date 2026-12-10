"""WHO EACH CLUB RE-SIGNS, IN THE PACK (Lane 318, re-sign preregistration section 8; Lane 321, round 3's 5 and 6).

`fit_resign` fits the gated choice (the model or the labeled rates) and the new deal's cost on every event the
pack can label. `read_resigns` gives each deal ending from the season before the draft through the horizon's
next to last season its probability, its expected cost and the seasons it counts in. `pending_contracts` finds
the pending free agents: deals ending the season before the draft, the player under no deal in the league year.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final, Literal

import numpy as np
import pandas as pd

from research.draftsim.value.load import ContractView
from research.draftsim.value.resign import (
    ApyModel,
    CalibratedTrees,
    FallbackTable,
    fit_apy,
    fit_calibrated_trees,
    fit_fallback,
)
from research.draftsim.value.resign_events import (
    PRACTICE,
    SEASONS_PAST_END,
    ClubBooks,
    Expiry,
    cap_of,
    contract_end,
    feature_row,
    labeled_events,
)
from research.draftsim.value.resign_reads import SeasonReads

FIRST_EVENT_END: Final = 2013
# The last expiry a pack can label ends two seasons before its draft: the next league year is over.
LABEL_LAG: Final = 2

Choice = Literal["model", "fallback"]


@dataclass(frozen=True)
class ResignFits:
    choice: Choice
    predictor: CalibratedTrees | FallbackTable
    apy: ApyModel
    events: int
    reads: SeasonReads  # every player's season reads, for the expiring players (round 2)

    def probabilities(self, frame: pd.DataFrame) -> np.ndarray:
        return self.predictor.predict(frame)

    def payload(self) -> dict[str, Any]:
        return {"choice": self.choice, "events": self.events, "predictor": self.predictor.payload(),
                "apy": self.apy.payload()}  # fmt: skip


def fit_resign(
    contracts: Sequence[ContractView], values: pd.DataFrame, caps: Mapping[int, float], draft_year: int, *, model: bool
) -> ResignFits:
    events = labeled_events(contracts, values, caps, range(FIRST_EVENT_END, draft_year - LABEL_LAG + 1))
    if events.empty:
        raise ValueError(f"no re-sign events end from {FIRST_EVENT_END} to {draft_year - LABEL_LAG}.")
    predictor: CalibratedTrees | FallbackTable = fit_calibrated_trees(events) if model else fit_fallback(events)
    return ResignFits("model" if model else "fallback", predictor, fit_apy(events), len(events), SeasonReads.of(values))


@dataclass(frozen=True)
class Resign:
    """A deal ending after `end`: the chance his club re-signs him, the new deal's APY if it does (dollars, at
    the cap of league year `end + 1`) and the horizon seasons the re-signing counts in."""

    probability: float
    expected_apy: float
    end: int
    seasons: tuple[int, ...]

    def payload(self) -> dict[str, Any]:
        return {"probability": round(self.probability, 3), "expected_apy": round(self.expected_apy),
                "seasons": list(self.seasons)}  # fmt: skip


def counted_seasons(end: int, seasons: Sequence[int]) -> tuple[int, ...]:
    return tuple(s for s in seasons if end < s <= end + SEASONS_PAST_END)


def read_resigns(
    fits: ResignFits,
    expiries: Sequence[Expiry],
    books: ClubBooks,
    caps: Mapping[int, float],
    seasons: Sequence[int],
) -> dict[str, Resign]:
    """Each expiry whose re-signing would count in the horizon, keyed by player."""
    kept = [e for e in expiries if counted_seasons(e.end, seasons)]
    if not kept:
        return {}
    frame = pd.DataFrame([feature_row(e, books, caps, max(e.end, seasons[0])) for e in kept])
    probabilities = fits.probabilities(frame)
    shares = fits.apy.predict(frame)
    return {
        e.contract.key: Resign(float(p), float(share) * cap_of(caps, e.end + 1), e.end, counted_seasons(e.end, seasons))
        for e, p, share in zip(kept, probabilities, shares, strict=True)
    }


def pending_contracts(
    contracts: Sequence[ContractView], draft_year: int, rostered: Mapping[str, ContractView], *, live: bool
) -> dict[str, ContractView]:
    """Each player's latest non-practice deal ending after the season before the draft, when no deal holds him
    in the league year (the live pack also requires the source to call it active)."""
    out: dict[str, ContractView] = {}
    for contract in contracts:
        if contract.contract_type == PRACTICE or contract.key in rostered or (live and not contract.active):
            continue
        if contract_end(contract) != draft_year - 1:
            continue
        held = out.get(contract.key)
        if held is None or (contract.year_signed, contract.apy) > (held.year_signed, held.apy):
            out[contract.key] = contract
    return out
