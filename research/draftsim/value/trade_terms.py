"""THE TRADE TERMS: the position premiums `p[pos]`, the free-agency share and the seller rule, one versioned
`model_artifacts` row (`draftsim/trade-terms`, Lane 333 preregistration section 5), never code constants.

Lane 332 fit `p[pos]` on real veteran trades and reused Lane 331's free-agency share; Lane 333 fit `p[QB]` to the
founder's prices and the seller rule to the senders of the same trades. The pack build reads the latest version
and carries the values as pack fields; with no row the pack carries none (the engine reads `p = 1`, share 1, no
seller rule). `--task trade-terms` publishes a version from the fits' recorded outputs.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final

from sqlalchemy import Connection, text

from research.draftsim.value.teams_codes import POSITIONS
from research.errors import ResearchError
from research.model.artifacts import publish_artifact

TRADE_TERMS_ARTIFACT: Final = "draftsim/trade-terms"


class TradeTermsError(ResearchError, ValueError):
    """A trade-terms payload is malformed."""


@dataclass(frozen=True)
class SellerRule:
    """Lane 333 section 4: a rebuild club reads a veteran it sends, aged at least `rebuild_age` at the pack's first
    season, at `rebuild_discount` times his held worth in every season past the first. Amendment A3 (a founder
    ruling): the club never holds him below `going_rate_floor` times his going rate (0, no floor)."""

    rebuild_discount: float
    rebuild_age: float
    going_rate_floor: float = 0.0

    def payload(self) -> dict[str, float]:
        out = {"rebuild_discount": self.rebuild_discount, "rebuild_age": self.rebuild_age}
        if self.going_rate_floor:
            out["going_rate_floor"] = self.going_rate_floor
        return out

    @staticmethod
    def from_payload(raw: Mapping[str, Any]) -> "SellerRule":
        floor = float(raw.get("going_rate_floor", 0.0))
        if not 0.0 <= floor <= 1.0:
            raise TradeTermsError(f"the seller rule's going-rate floor {floor} is outside 0 to 1")
        return SellerRule(float(raw["rebuild_discount"]), float(raw["rebuild_age"]), floor)


@dataclass(frozen=True)
class TradeTerms:
    position_premium: Mapping[str, float]
    free_agency_share: float
    seller: SellerRule | None = None
    provenance: Mapping[str, str] = field(default_factory=dict)

    def premium_of(self, position: str) -> float:
        return self.position_premium.get(position, 1.0)

    def payload(self) -> dict[str, Any]:
        return {
            "position_premium": {pos: self.premium_of(pos) for pos in POSITIONS},
            "free_agency_share": self.free_agency_share,
            "seller_rule": self.seller.payload() if self.seller else None,
            "provenance": dict(self.provenance),
        }

    def pack_fields(self) -> dict[str, Any]:
        """What the pack carries (contracts §1, Lanes 332 and 333)."""
        out: dict[str, Any] = {
            "position_premium": {pos: self.premium_of(pos) for pos in POSITIONS},
            "free_agency_share": self.free_agency_share,
        }
        if self.seller is not None:
            out["seller_rule"] = self.seller.payload()
        return out

    @staticmethod
    def from_payload(payload: Mapping[str, Any]) -> "TradeTerms":
        try:
            premiums = {str(k): float(v) for k, v in payload["position_premium"].items()}
            share = float(payload["free_agency_share"])
            seller_raw = payload.get("seller_rule")
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise TradeTermsError(f"the trade terms payload is malformed: {error}") from error
        unknown = set(premiums) - set(POSITIONS)
        if unknown or not 0.0 <= share <= 1.0:
            raise TradeTermsError(f"trade terms out of range: positions {sorted(unknown)}, share {share}")
        try:
            seller = SellerRule.from_payload(seller_raw) if seller_raw else None
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise TradeTermsError(f"the seller rule is malformed: {error}") from error
        provenance = {str(k): str(v) for k, v in payload.get("provenance", {}).items()}
        return TradeTerms(premiums, share, seller, provenance)


# The terms as no row sets them: the engine's defaults, what a past pack reads before any fit.
NEUTRAL_TERMS: Final = TradeTerms({}, 1.0)


def latest_terms(conn: Connection) -> TradeTerms | None:
    row = conn.execute(
        text("select payload from research.model_artifacts where name = :n order by version desc limit 1"),
        {"n": TRADE_TERMS_ARTIFACT},
    ).first()
    return TradeTerms.from_payload(row.payload) if row is not None else None


def publish_terms(conn: Connection, terms: TradeTerms, at: datetime, fitted_on: str) -> int:
    version = int(
        conn.execute(
            text("select coalesce(max(version), 0) + 1 from research.model_artifacts where name = :n"),
            {"n": TRADE_TERMS_ARTIFACT},
        ).scalar_one()
    )
    publish_artifact(conn, TRADE_TERMS_ARTIFACT, version, terms.payload(), at, fitted_on)
    return version


def terms_from_fits(
    premium_results: Mapping[str, Any],
    free_agency_share: float,
    qb_fit: Mapping[str, Any] | None = None,
    seller_fit: Mapping[str, Any] | None = None,
    seller_floor: float = 0.0,
) -> TradeTerms:
    """The terms from the fits' recorded outputs: Lane 332's premium table (its `position-premium` results), Lane
    331's share, Lane 333's `p[QB]` (the engine fit's `p_qb`) and seller rule (the `qb-prices` run's `chosen`), with
    amendment A3's going-rate floor."""
    try:
        premiums = {str(pos): float(row["p"]) for pos, row in premium_results["table"].items()}
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise TradeTermsError(f"the premium results carry no table: {error}") from error
    provenance = {"position_premium": "lane 332 position-premium fit", "free_agency_share": "lane 331 fit"}
    if qb_fit is not None:
        premiums["QB"] = float(qb_fit["p_qb"])
        provenance["QB"] = "lane 333 founder's prices fit (TestQBPremiumFit)"
    seller = None
    if seller_fit is not None and seller_fit["seller"]["chosen"] is not None:
        chosen = seller_fit["seller"]["chosen"]
        seller = SellerRule(float(chosen["rebuild_discount"]), float(chosen["rebuild_age"]), seller_floor)
        provenance["seller_rule"] = "lane 333 seller grid (qb-prices)"
        if seller_floor:
            provenance["going_rate_floor"] = "lane 333 amendment A3, a founder ruling"
    return TradeTerms.from_payload(
        {"position_premium": premiums, "free_agency_share": free_agency_share,
         "seller_rule": seller.payload() if seller else None, "provenance": provenance}
    )  # fmt: skip
