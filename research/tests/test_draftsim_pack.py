"""The pack's version, its alignment and schema checks, the store writes, the gates record and the trade
gate's judgment, on hand-built fixtures (no store)."""

import gzip
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from research.draftsim import pack as pack_module
from research.draftsim.pack import LATEST_KEY, PACK_PREFIX, PackError, pack_schema_path, pack_version, validate_pack
from research.draftsim.value import run as run_module
from research.draftsim.value.results import REAL_TRADE_LABEL, FallbackPiece, GateRecord
from research.draftsim.value.trade_gate import DraftGate, Offer, PricedTrade, judge, round_one_split

BUILT_AT = datetime(2026, 12, 9, 15, 30, tzinfo=UTC)
SEASONS = [2026, 2027]
NEXT_ARTIFACT_VERSION = 4
LOPSIDED_LOSS = -20.0
EVEN_GAIN = 1.0


def _pack(slots: int = 2) -> dict[str, Any]:
    width = len(SEASONS)
    return {
        "version": pack_version(2026, BUILT_AT),
        "built_at": "2026-12-09T15:30:00Z",
        "seasons": SEASONS,
        "order": {"picks": [{"overall": n} for n in range(1, slots + 1)]},
        "slot_value": [{"overall": n, "surplus_by_season": [1] * width} for n in range(1, slots + 1)],
        "future_picks": [{"surplus_by_season": [0] * width}],
        "rookie_scale": [{"cap_by_season": [1] * width}],
        "players": [{"worth_by_season": [2] * width}],
        "prospects": [{"worth_by_season": [3] * width}],
        "teams": [{"team": "Chicago Bears", "season_weights": [1.0] * width}],
    }


def _version_only_schema(tmp_path: Path) -> Path:
    path = tmp_path / "schema.json"
    path.write_text(json.dumps({"type": "object", "required": ["version"]}))
    return path


def test_version_names_the_draft_and_the_minute() -> None:
    assert pack_version(2026, BUILT_AT) == "2026-20261209T1530Z"


def test_an_aligned_pack_passes(tmp_path: Path) -> None:
    validate_pack(_pack(), _version_only_schema(tmp_path))


def test_a_short_season_array_is_refused(tmp_path: Path) -> None:
    broken = _pack()
    broken["players"] = [{"worth_by_season": [2]}]
    with pytest.raises(PackError, match=r"players\.worth_by_season"):
        validate_pack(broken, _version_only_schema(tmp_path))


def test_slot_values_must_cover_every_slot(tmp_path: Path) -> None:
    broken = _pack(slots=3)
    broken["slot_value"] = broken["slot_value"][:2]
    with pytest.raises(PackError, match="every overall slot"):
        validate_pack(broken, _version_only_schema(tmp_path))


def test_the_schema_names_where_it_broke(tmp_path: Path) -> None:
    with pytest.raises(PackError, match="the root"):
        validate_pack({k: v for k, v in _pack().items() if k != "version"}, _version_only_schema(tmp_path))


def test_the_shared_small_pack_meets_the_shared_schema() -> None:
    schema = pack_schema_path()
    small = schema.with_name("pack-small.json")
    if not schema.exists() or not small.exists():
        pytest.skip("the shared pack schema lands with the engine lane")
    validate_pack(json.loads(small.read_text()), schema)


class _FakeStore:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def put(self, key: str, body: bytes, content_type: str) -> None:
        self.objects[key] = (body, content_type)


class _Scalar:
    def scalar_one(self) -> int:
        return NEXT_ARTIFACT_VERSION


class _FakeConn:
    def execute(self, *_args: object) -> _Scalar:
        return _Scalar()


class _Fits:
    def payload(self) -> dict[str, Any]:
        return {"draft_year": 2026}


def test_publish_writes_the_pack_then_the_pointer_then_both_artifacts(monkeypatch: pytest.MonkeyPatch) -> None:
    published: list[tuple[str, int]] = []
    monkeypatch.setattr(
        pack_module, "publish_artifact", lambda _c, name, version, *_rest: published.append((name, version))
    )
    store, pack = _FakeStore(), _pack()
    version = pack_module.publish_pack(_FakeConn(), store, pack, _Fits())  # type: ignore[arg-type]
    assert version == NEXT_ARTIFACT_VERSION
    assert list(store.objects) == [f"{PACK_PREFIX}/{pack['version']}.json.gz", LATEST_KEY]
    body, content_type = store.objects[f"{PACK_PREFIX}/{pack['version']}.json.gz"]
    assert content_type == "application/gzip"
    assert json.loads(gzip.decompress(body)) == pack
    assert json.loads(store.objects[LATEST_KEY][0]) == {"version": pack["version"], "built_at": pack["built_at"]}
    assert published == [
        (pack_module.PACK_ARTIFACT, NEXT_ARTIFACT_VERSION),
        (pack_module.FITS_ARTIFACT, NEXT_ARTIFACT_VERSION),
    ]


def test_gate_record_round_trips_with_its_fallback() -> None:
    record = GateRecord(frozenset({"LS"}), 0.5, {"BUF": [1.0, -2.0]}).with_fallback(
        FallbackPiece("trade:margin", REAL_TRADE_LABEL)
    )
    assert GateRecord.from_payload(json.loads(json.dumps(record.payload()))) == record


def _gate(draft: int, real_gains: tuple[float, float]) -> DraftGate:
    trade = PricedTrade(draft, f"t{draft}", ("BUF", "CHI"), real_gains, (0.0, 0.0))
    return DraftGate(draft, [trade], 0, [Offer(draft, "BUF", LOPSIDED_LOSS)])


def test_judge_takes_the_smallest_margin_that_declines_lopsided_offers() -> None:
    gates = [_gate(2016, (EVEN_GAIN, EVEN_GAIN)), _gate(2017, (EVEN_GAIN, -EVEN_GAIN))]
    result = judge(gates, *round_one_split(gates))
    assert result.m0 == 0.0
    assert result.m0_found
    assert result.lopsided_rate == 1.0
    assert result.real_rate == pytest.approx(0.5)
    assert not result.real_passed
    assert [d["both_accept"] for d in result.per_draft] == [1.0, 0.0]


def test_a_class_with_no_board_fails_the_pack(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run_module, "latest_record", lambda _conn: GateRecord(frozenset(), 0.0, {}))
    monkeypatch.setattr(run_module, "read_board", lambda _conn, _year, _now: [])
    with pytest.raises(PackError, match="the 2027 class has no prospect board"):
        run_module.run_pack(_FakeConn(), _FakeStore(), 2027, BUILT_AT, lambda *_args: None)  # type: ignore[arg-type]


def _small_pack() -> dict[str, Any]:
    return json.loads(pack_schema_path().with_name("pack-small.json").read_text())  # type: ignore[no-any-return]


def test_the_small_pack_carries_the_resign_fields() -> None:
    small = _small_pack()
    assert any("resign" in p for p in small["players"])
    assert all("resign" in p for p in small["pending_free_agents"])
    assert all("expected_resigns" in c for t in small["teams"] for c in t["cap"])


def test_a_pending_free_agent_must_align_too(tmp_path: Path) -> None:
    pack = _pack() | {"pending_free_agents": [{"worth_by_season": [1]}]}
    with pytest.raises(PackError, match="pending_free_agents"):
        validate_pack(pack, _version_only_schema(tmp_path))


def test_an_older_pack_without_the_resign_fields_still_passes() -> None:
    small = _small_pack()
    small.pop("pending_free_agents")
    for player in small["players"]:
        player.pop("resign", None)
    for team in small["teams"]:
        for line in team["cap"]:
            line.pop("expected_resigns")
    validate_pack(small, pack_schema_path())


def test_a_pack_may_carry_the_need_rule() -> None:
    """Lane 324: the league median and the depth weights are optional, and the schema reads them."""
    small = _small_pack()
    small["teams_median_by_position"] = {"QB": 23.3, "LS": 1.06}
    small["need_depth_weights"] = {"QB": [1.0, 0.2, 0.05, 0.0]}
    validate_pack(small, pack_schema_path())
    small["need_depth_weights"] = {"QB": [1.5]}
    with pytest.raises(PackError, match="need_depth_weights"):
        validate_pack(small, pack_schema_path())
