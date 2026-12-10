"""THE GATES' RECORD: what the preregistered gates decided, the input every pack reads (spec 9).

The gates run as a research round (`python -m research.draftsim --task gates`), not nightly: they
rebuild ten past packs. Their record is a `model_artifacts` row (`draftsim/gates`), and each pack
reads the latest: the positions on the contracts-only fallback, the base margin `m0`, each team's
overpayments for its margin, and the labeled fallbacks the product shows.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Final

from sqlalchemy import Connection, text

from research.draftsim.value.projection import PositionGate
from research.draftsim.value.trade_gate import TradeGateResult
from research.model.artifacts import publish_artifact

GATES_ARTIFACT: Final = "draftsim/gates"
POSITION_WORDS: Final = {
    "QB": "Quarterback", "RB": "Running back", "WR": "Wide receiver", "TE": "Tight end", "OT": "Tackle",
    "IOL": "Interior line", "EDGE": "Edge rusher", "IDL": "Interior defensive line", "LB": "Linebacker",
    "CB": "Cornerback", "S": "Safety", "K": "Kicker", "P": "Punter", "LS": "Long snapper",
}  # fmt: skip
REAL_TRADE_LABEL: Final = "Computer teams may turn down some trades real teams made"
WIDE_MARGIN_LABEL: Final = "Computer teams weigh trades with a wide margin this week"
RESIGN_PIECE: Final = "resign"
RESIGN_LABEL: Final = "The chance to re-sign uses past rates by position, starting role and play"
# Round 4 adopted early (round 4 amendment A2.1): its own piece, so `resign` keeps meaning the past rates.
RESIGN_INTERIM_PIECE: Final = "resign:interim"
RESIGN_INTERIM_LABEL: Final = (
    "The chance to re-sign comes from a newer model, adopted early and checked again in March before the draft"
)


@dataclass(frozen=True)
class FallbackPiece:
    piece: str
    label: str


@dataclass(frozen=True)
class GateRecord:
    failed_positions: frozenset[str]
    m0: float
    overpayments: Mapping[str, Sequence[float]]
    fallbacks: tuple[FallbackPiece, ...] = field(default_factory=tuple)
    pick_rule: bool = False  # round 3 passed: current picks are worth what the team's pick rule takes there
    resign_model: bool = False  # Lane 318's gate passed: the chance to re-sign comes from the model, not the rates
    resign_round: int = 3  # the model's round: 3, or 4 once round 4's gate passed (Lane 326)
    resign_status: str = ""  # how the round got there: "interim, fourth look", "confirmed", ... (amendment A2)
    qb_veteran_premium: float = 1.0  # Lane 328: the multiplier on a veteran quarterback's worth in every frame

    def payload(self) -> dict[str, Any]:
        return {"failed_positions": sorted(self.failed_positions), "m0": self.m0,
                "overpayments": {t: [round(x, 4) for x in v] for t, v in sorted(self.overpayments.items())},
                "fallbacks": [{"piece": f.piece, "label": f.label} for f in self.fallbacks],
                "pick_rule": self.pick_rule, "resign_model": self.resign_model,
                "resign_round": self.resign_round, "resign_status": self.resign_status,
                "qb_veteran_premium": self.qb_veteran_premium}  # fmt: skip

    @staticmethod
    def from_payload(payload: Mapping[str, Any]) -> "GateRecord":
        return GateRecord(
            frozenset(payload["failed_positions"]), float(payload["m0"]),
            {str(t): [float(x) for x in v] for t, v in payload["overpayments"].items()},
            tuple(FallbackPiece(str(f["piece"]), str(f["label"])) for f in payload["fallbacks"]),
            bool(payload.get("pick_rule", False)), bool(payload.get("resign_model", False)),
            int(payload.get("resign_round", 3)), str(payload.get("resign_status", "")),
            float(payload.get("qb_veteran_premium", 1.0)),
        )  # fmt: skip

    def with_fallback(self, piece: FallbackPiece) -> "GateRecord":
        return replace(self, fallbacks=(*self.fallbacks, piece))

    def with_resign(self, *, passed: bool) -> "GateRecord":
        """The record after the re-sign gate: the model on a pass, the labeled rates on a failure."""
        kept = tuple(f for f in self.fallbacks if f.piece != RESIGN_PIECE)
        fallbacks = kept if passed else (*kept, FallbackPiece(RESIGN_PIECE, RESIGN_LABEL))
        return replace(self, fallbacks=fallbacks, resign_model=passed)

    def with_resign_round(self, resign_round: int, status: str, *, interim: bool = False) -> "GateRecord":
        """The record with the model in `resign_round`'s features; an interim adoption names itself in a fallback
        piece of its own (amendment A2)."""
        kept = tuple(f for f in self.fallbacks if f.piece not in (RESIGN_PIECE, RESIGN_INTERIM_PIECE))
        fallbacks = (*kept, FallbackPiece(RESIGN_INTERIM_PIECE, RESIGN_INTERIM_LABEL)) if interim else kept
        return replace(self, fallbacks=fallbacks, resign_model=True, resign_round=resign_round, resign_status=status)

    def for_pack(self) -> "GateRecord":
        """The record a pack reads: off the model, the `resign` fallback is always named (older records lack it)."""
        if self.resign_model or any(f.piece == RESIGN_PIECE for f in self.fallbacks):
            return self
        return self.with_fallback(FallbackPiece(RESIGN_PIECE, RESIGN_LABEL))


def record_from(values: Mapping[str, PositionGate], trades: TradeGateResult) -> GateRecord:
    failed = frozenset(pos for pos, gate in values.items() if not gate.passed)
    fallbacks = [
        FallbackPiece(f"value:{pos}", f"{POSITION_WORDS[pos]} values use contracts and playing time only")
        for pos in sorted(failed)
    ]
    if not trades.m0_found:
        fallbacks.append(FallbackPiece("trade:margin", WIDE_MARGIN_LABEL))
    elif not trades.real_passed:
        fallbacks.append(FallbackPiece("trade:margin", REAL_TRADE_LABEL))
    return GateRecord(failed, trades.m0, trades.overpayments, tuple(fallbacks))


def publish_record(conn: Connection, record: GateRecord, at: datetime, fitted_on: str) -> int:
    version = int(
        conn.execute(
            text("select coalesce(max(version), 0) + 1 from research.model_artifacts where name = :n"),
            {"n": GATES_ARTIFACT},
        ).scalar_one()
    )
    publish_artifact(conn, GATES_ARTIFACT, version, record.payload(), at, fitted_on)
    return version


def latest_record(conn: Connection) -> GateRecord | None:
    row = conn.execute(
        text("select payload from research.model_artifacts where name = :n order by version desc limit 1"),
        {"n": GATES_ARTIFACT},
    ).first()
    return GateRecord.from_payload(row.payload) if row is not None else None
