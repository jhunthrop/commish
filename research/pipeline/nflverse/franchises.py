"""EVERY SPELLING OF AN NFL CLUB, FOLDED TO TODAY'S NFLVERSE CODE (Lane 311, the mock draft's sources).

The mock draft keys clubs by nflverse's current 32 (`LA`, `LV`, `LAC`, `WAS`), and its sources spell them four
other ways: nflverse's historical codes (`OAK`, `SD`, `STL`), Pro Football Reference's (`GNB`, `SDG`, `RAI`,
`PHO`), names (`Bengals`, `Washington Redskins`, `SEA/DEN` for a contract that changed hands) and ESPN's club
ids (College Football Data's `nflTeamId`). A franchise that moved folds onto today's code; an unknown spelling
is schema drift and fails loudly, never a dropped club.
"""

from types import MappingProxyType
from typing import Final

from research.errors import SchemaDriftError
from research.pipeline.nflverse.team_codes import (
    ESPN_PRO_TEAM_IDS,
    NFL_TEAM_ABBREVIATIONS,
    product_team_code,
    source_team_code,
)

NFLVERSE_TEAM_CODES: Final = tuple(sorted(source_team_code(code) for code in NFL_TEAM_ABBREVIATIONS))
_CURRENT: Final = frozenset(NFLVERSE_TEAM_CODES)

# Pro Football Reference's spellings that are not nflverse's (draft_picks.csv), and the Phoenix years.
_PFR_CODES: Final = MappingProxyType({
    "GNB": "GB", "KAN": "KC", "NWE": "NE", "NOR": "NO", "SFO": "SF", "TAM": "TB", "SDG": "LAC", "LVR": "LV",
    "RAI": "LV", "RAM": "LA", "PHO": "ARI", "LAR": "LA", "WSH": "WAS",
})  # fmt: skip

# Every nickname the sources use, today's and the old ones (`Redskins`, `Oilers`), to the franchise's code.
_NICKNAMES: Final = MappingProxyType({
    "Cardinals": "ARI", "Falcons": "ATL", "Ravens": "BAL", "Bills": "BUF", "Panthers": "CAR", "Bears": "CHI",
    "Bengals": "CIN", "Browns": "CLE", "Cowboys": "DAL", "Broncos": "DEN", "Lions": "DET", "Packers": "GB",
    "Texans": "HOU", "Colts": "IND", "Jaguars": "JAX", "Chiefs": "KC", "Chargers": "LAC", "Rams": "LA",
    "Raiders": "LV", "Dolphins": "MIA", "Vikings": "MIN", "Patriots": "NE", "Saints": "NO", "Giants": "NYG",
    "Jets": "NYJ", "Eagles": "PHI", "Steelers": "PIT", "Seahawks": "SEA", "49ers": "SF", "Buccaneers": "TB",
    "Titans": "TEN", "Commanders": "WAS", "Redskins": "WAS", "Washington": "WAS", "Oilers": "TEN",
})  # fmt: skip
_WASHINGTON_FOOTBALL_TEAM: Final = "Washington Football Team"
_HANDED_ON: Final = "/"


def current_team_code(code: str) -> str:
    """An nflverse or Pro Football Reference club code, today's nflverse code (`OAK` and `RAI` are `LV`)."""
    trimmed = code.strip()
    if trimmed in _CURRENT:
        return trimmed
    pfr = _PFR_CODES.get(trimmed)
    if pfr is not None:
        return pfr
    return source_team_code(product_team_code(trimmed))


def team_code_for_name(name: str) -> str:
    """A nickname (`Bengals`), a full name (`St. Louis Rams`) or a handed-on pair of codes (`SEA/DEN`, the
    holder last), as today's nflverse code."""
    trimmed = name.strip()
    if _HANDED_ON in trimmed:
        return current_team_code(trimmed.rsplit(_HANDED_ON, 1)[1])
    if trimmed == _WASHINGTON_FOOTBALL_TEAM:
        return "WAS"
    nickname = _NICKNAMES.get(trimmed)
    if nickname is None and " " in trimmed:
        nickname = _NICKNAMES.get(trimmed.rsplit(" ", 1)[1])
    if nickname is None:
        raise SchemaDriftError(f"{name!r} names no NFL club this adapter knows; the source's spelling changed.")
    return nickname


_ESPN_IDS: Final = MappingProxyType({espn: source_team_code(code) for code, espn in ESPN_PRO_TEAM_IDS.items()})


# The eight divisions as aligned since 2002, today's codes; a club's conference is its division's first word.
DIVISIONS: Final = MappingProxyType({
    "AFC East": ("BUF", "MIA", "NE", "NYJ"), "AFC North": ("BAL", "CIN", "CLE", "PIT"),
    "AFC South": ("HOU", "IND", "JAX", "TEN"), "AFC West": ("DEN", "KC", "LAC", "LV"),
    "NFC East": ("DAL", "NYG", "PHI", "WAS"), "NFC North": ("CHI", "DET", "GB", "MIN"),
    "NFC South": ("ATL", "CAR", "NO", "TB"), "NFC West": ("ARI", "LA", "SEA", "SF"),
})  # fmt: skip
DIVISION_OF: Final = MappingProxyType({team: name for name, teams in DIVISIONS.items() for team in teams})


def conference_of(team: str) -> str:
    return DIVISION_OF[team].split(" ", 1)[0]


def team_code_for_espn_id(espn_id: int) -> str:
    """ESPN's club id (College Football Data's `nflTeamId`), as today's nflverse code."""
    code = _ESPN_IDS.get(espn_id)
    if code is None:
        raise SchemaDriftError(f"ESPN club id {espn_id} is not one of the 32 this adapter knows.")
    return code
