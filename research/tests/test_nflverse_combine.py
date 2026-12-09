"""The combine (Lane 311): a drill not run is NULL, height is stored in inches, a row with neither id keys on
its season, name and school, and the drafting club is today's code. Real rows cut 2026-12-09."""

from datetime import UTC, datetime
from typing import Final

from research.pipeline.nflverse.combine import height_inches, map_combine
from research.tests.nflverse_fixtures import fixture_rows

_FIXTURE: Final = "combine_sample.csv"
_READ_AT: Final = datetime(2026, 12, 9, 5, 0, tzinfo=UTC)
_SIX_TWO: Final = 74
_ABRAHAM_FORTY: Final = 4.55


def _by_name() -> dict[str, dict[str, object]]:
    return {str(r["player_name"]): r for r in map_combine(fixture_rows(_FIXTURE), _READ_AT)}


def test_combine_blank_drills_null() -> None:
    abraham = _by_name()["John Abraham"]
    assert abraham["bench"] is None
    assert abraham["cone"] is None
    assert abraham["forty"] == _ABRAHAM_FORTY


def test_combine_height_inches() -> None:
    assert height_inches("6-2") == _SIX_TWO
    assert height_inches("") is None
    assert height_inches("74") is None
    assert _by_name()["Kyle Allamon"]["ht_in"] == _SIX_TWO


def test_combine_without_ids_keys_on_name() -> None:
    allamon = _by_name()["Kyle Allamon"]
    assert allamon["combine_id"] == "name:2000:Kyle Allamon:Texas Tech"
    assert allamon["draft_team"] is None


def test_combine_draft_team_is_a_code() -> None:
    rows = _by_name()
    assert rows["John Abraham"]["draft_team"] == "NYJ"
    assert len(rows) == len(fixture_rows(_FIXTURE))
