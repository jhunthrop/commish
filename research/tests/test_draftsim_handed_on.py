"""A contract the source lists under a pair of clubs (`LV/BAL`) belongs to the club the player played for (Lane 321).

The pair names both clubs of a trade, in no fixed order: in one dev trade the player who moved from Cleveland
and the one who moved to Cleveland both read `LAR/CLE`. Taking the last code put Maxx Crosby on Baltimore while
he played every 2026 game for Las Vegas."""

import pandas as pd

from research.draftsim.value.load import ContractView, handed_on_clubs, resolve_handed_on


def _deal(source_team: str, team: str, signed: int = 2025, years: int = 3, player: str = "00-1") -> ContractView:
    return ContractView(f"{player}:{signed}", player, 1, "Player", "EDGE", team, signed, years, 1.0, None, True, {},
                        handed_on=handed_on_clubs(source_team))  # fmt: skip


def _seasons(*rows: tuple[str, int, str]) -> pd.DataFrame:
    return pd.DataFrame([{"player_id": p, "season": s, "team": t} for p, s, t in rows])


def test_the_pair_is_read_as_its_clubs_in_todays_codes() -> None:
    assert handed_on_clubs("LV/BAL") == ("LV", "BAL")
    assert handed_on_clubs("LAR/CLE") == ("LA", "CLE")
    assert handed_on_clubs("TEN/LV/IND") == ("TEN", "LV", "IND")
    assert handed_on_clubs("Raiders") == ()


def test_a_pair_deal_belongs_to_the_club_he_played_for_last_in_its_seasons() -> None:
    crosby = _deal("LV/BAL", "BAL")
    verse = _deal("LAR/CLE", "CLE", signed=2024, years=4, player="00-2")
    garrett = _deal("LAR/CLE", "CLE", player="00-3")
    seasons = _seasons(("00-1", 2025, "LV"), ("00-1", 2026, "LV"), ("00-2", 2025, "LA"), ("00-2", 2026, "CLE"),
                       ("00-3", 2025, "CLE"), ("00-3", 2026, "LA"))  # fmt: skip
    resolved = {c.key: c.team for c in resolve_handed_on((crosby, verse, garrett), seasons)}
    assert resolved == {"00-1": "LV", "00-2": "CLE", "00-3": "LA"}


def test_without_evidence_the_source_club_stands() -> None:
    no_rows = _deal("LV/BAL", "BAL")
    third_club = _deal("LV/BAL", "BAL", player="00-2")
    both = _deal("LV/BAL", "BAL", player="00-3")
    after_the_deal = _deal("LV/BAL", "BAL", signed=2015, years=2, player="00-4")
    plain = _deal("Raiders", "LV", player="00-5")
    seasons = _seasons(("00-2", 2026, "KC"), ("00-3", 2026, "LV"), ("00-3", 2026, "BAL"), ("00-4", 2026, "LV"),
                       ("00-5", 2026, "KC"))  # fmt: skip
    resolved = {c.key: c.team for c in resolve_handed_on((no_rows, third_club, both, after_the_deal, plain), seasons)}
    assert resolved == {"00-1": "BAL", "00-2": "BAL", "00-3": "BAL", "00-4": "BAL", "00-5": "LV"}
