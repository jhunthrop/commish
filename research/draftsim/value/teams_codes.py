"""Team codes and positions the draft pack speaks (contracts: nflverse's current 32, the one position list)."""

from types import MappingProxyType
from typing import Final

from research.pipeline.nflverse.team_codes import NFL_TEAM_ABBREVIATIONS, product_team_code, source_team_code

# nflverse's current 32: `LA`, `WAS`, `LAC`, `LV` (contracts, "Team codes").
NFLVERSE_TEAMS: Final = tuple(sorted(source_team_code(code) for code in NFL_TEAM_ABBREVIATIONS))

TEAM_NAMES: Final = MappingProxyType({
    "ARI": "Arizona", "ATL": "Atlanta", "BAL": "Baltimore", "BUF": "Buffalo", "CAR": "Carolina",
    "CHI": "Chicago", "CIN": "Cincinnati", "CLE": "Cleveland", "DAL": "Dallas", "DEN": "Denver",
    "DET": "Detroit", "GB": "Green Bay", "HOU": "Houston", "IND": "Indianapolis", "JAX": "Jacksonville",
    "KC": "Kansas City", "LA": "Los Angeles Rams", "LAC": "Los Angeles Chargers", "LV": "Las Vegas",
    "MIA": "Miami", "MIN": "Minnesota", "NE": "New England", "NO": "New Orleans", "NYG": "New York Giants",
    "NYJ": "New York Jets", "PHI": "Philadelphia", "PIT": "Pittsburgh", "SEA": "Seattle", "SF": "San Francisco",
    "TB": "Tampa Bay", "TEN": "Tennessee", "WAS": "Washington",
})  # fmt: skip

POSITIONS: Final = ("QB", "RB", "WR", "TE", "OT", "IOL", "EDGE", "IDL", "LB", "CB", "S", "K", "P", "LS")

_POSITION_MAP: Final = MappingProxyType({
    "QB": "QB", "RB": "RB", "HB": "RB", "FB": "RB", "WR": "WR", "TE": "TE",
    "T": "OT", "OT": "OT", "LT": "OT", "RT": "OT",
    "G": "IOL", "C": "IOL", "OL": "IOL", "OG": "IOL", "LG": "IOL", "RG": "IOL", "IOL": "IOL",
    "DE": "EDGE", "OLB": "EDGE", "EDGE": "EDGE", "ED": "EDGE",
    "DT": "IDL", "NT": "IDL", "DL": "IDL", "IDL": "IDL",
    "ILB": "LB", "MLB": "LB", "LB": "LB",
    "CB": "CB", "DB": "CB",
    "S": "S", "FS": "S", "SS": "S", "SAF": "S",
    "K": "K", "PK": "K", "P": "P", "LS": "LS",
})  # fmt: skip

# Preregistration 1.5: the group a thin position pools its contracts with.
POSITION_GROUPS: Final = MappingProxyType({
    "QB": ("QB",), "RB": ("RB",), "WR": ("WR",), "TE": ("TE",),
    "OT": ("OT", "IOL"), "IOL": ("OT", "IOL"), "EDGE": ("EDGE", "IDL"), "IDL": ("EDGE", "IDL"),
    "LB": ("LB", "S"), "CB": ("CB", "S"), "S": ("CB", "S"), "K": ("K", "P", "LS"), "P": ("K", "P", "LS"),
    "LS": ("K", "P", "LS"),
})  # fmt: skip

# Preregistration 1.7: starters per position.
STARTERS: Final = MappingProxyType({
    "QB": 1, "RB": 1, "WR": 3, "TE": 1, "OT": 2, "IOL": 3, "EDGE": 2, "IDL": 2, "LB": 2, "CB": 3, "S": 2,
    "K": 1, "P": 1, "LS": 1,
})  # fmt: skip


# Pro Football Reference's spellings, which nflverse's draft picks carry.
_PFR_CODES: Final = MappingProxyType({
    "GNB": "GB", "KAN": "KC", "LVR": "LV", "NOR": "NO", "NWE": "NE", "SDG": "LAC", "SFO": "SF", "TAM": "TB",
    "LAR": "LA", "STL": "LA", "OAK": "LV", "SD": "LAC",
})  # fmt: skip


def current_team_code(code: str) -> str:
    """Any nflverse or PFR spelling (STL, SD, OAK, GNB included) as today's nflverse code."""
    mapped = _PFR_CODES.get(code.strip().upper(), code.strip().upper())
    return source_team_code(product_team_code(mapped))


def pack_position(raw: str | None) -> str | None:
    """A snap, roster or contract position as one of `POSITIONS`, or None when it names none."""
    if raw is None:
        return None
    return _POSITION_MAP.get(raw.strip().upper())
