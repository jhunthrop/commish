"""Every club spelling the mock draft's sources use folds to today's nflverse code (Lane 311)."""

import pytest

from research.errors import SchemaDriftError
from research.pipeline.nflverse.franchises import (
    NFLVERSE_TEAM_CODES,
    current_team_code,
    team_code_for_espn_id,
    team_code_for_name,
)


def test_the_32_codes_are_nflverses() -> None:
    assert len(NFLVERSE_TEAM_CODES) == len(set(NFLVERSE_TEAM_CODES)) == 32  # noqa: PLR2004 - the league
    assert {"LA", "LV", "LAC", "WAS"} <= set(NFLVERSE_TEAM_CODES)


@pytest.mark.parametrize(
    ("code", "current"),
    [("OAK", "LV"), ("SD", "LAC"), ("STL", "LA"), ("GNB", "GB"), ("SDG", "LAC"), ("RAI", "LV"), ("PHO", "ARI"),
     ("LAR", "LA"), ("LVR", "LV"), ("KAN", "KC"), ("WAS", "WAS"), ("LA", "LA")],
)  # fmt: skip
def test_historical_codes_fold_to_today(code: str, current: str) -> None:
    assert current_team_code(code) == current


@pytest.mark.parametrize(
    ("name", "code"),
    [("Bengals", "CIN"), ("Redskins", "WAS"), ("Washington Football Team", "WAS"), ("St. Louis Rams", "LA"),
     ("San Diego Chargers", "LAC"), ("Oakland Raiders", "LV"), ("Oilers", "TEN"), ("SEA/DEN", "DEN"),
     ("NE/LV", "LV"), ("San Francisco 49ers", "SF")],
)  # fmt: skip
def test_names_fold_to_today(name: str, code: str) -> None:
    assert team_code_for_name(name) == code


def test_espn_ids_fold_to_nflverse_codes() -> None:
    assert team_code_for_espn_id(14) == "LA"
    assert team_code_for_espn_id(19) == "NYG"
    assert team_code_for_espn_id(20) == "NYJ"


def test_an_unknown_spelling_fails_loudly() -> None:
    with pytest.raises(SchemaDriftError):
        team_code_for_name("Pirates")
    with pytest.raises(SchemaDriftError):
        team_code_for_espn_id(99)
    with pytest.raises(SchemaDriftError):
        current_team_code("XYZ")
