"""THE MOCK DRAFT'S ONE POSITION LIST (contracts doc: `QB RB WR TE OT IOL EDGE IDL LB CB S K P LS`), and every
source spelling folded onto it (Lane 311).

Calls (recorded in the lane report): an outside linebacker is an edge rusher, a generic defensive back is a
corner, a generic offensive lineman is interior, a fullback is a running back and a kick returner a
receiver. A pair such as PFN's `DT/EDGE` is the first position it names (Lane 317). An unknown spelling is
schema drift and fails loudly. A generic line or secondary word (`OL`, `DL`, `DB`) says less than a board's
specific one, and does not vote when the boards settle a prospect's position (Lane 326).
"""

from types import MappingProxyType
from typing import Final

from research.errors import SchemaDriftError

_PAIR: Final = "/"
POSITIONS: Final = ("QB", "RB", "WR", "TE", "OT", "IOL", "EDGE", "IDL", "LB", "CB", "S", "K", "P", "LS")

_SPELLINGS: Final = MappingProxyType({
    # College Football Data's words
    "quarterback": "QB", "running back": "RB", "fullback": "RB", "wide receiver": "WR", "kick returner": "WR",
    "tight end": "TE", "offensive tackle": "OT", "offensive guard": "IOL", "center": "IOL",
    "defensive end": "EDGE", "defensive edge": "EDGE", "outside linebacker": "EDGE", "defensive tackle": "IDL",
    "nose tackle": "IDL", "linebacker": "LB", "inside linebacker": "LB", "cornerback": "CB",
    "defensive back": "CB", "safety": "S", "place kicker": "K", "punter": "P", "long snapper": "LS",
    # abbreviations
    "qb": "QB", "rb": "RB", "hb": "RB", "fb": "RB", "wr": "WR", "te": "TE", "ot": "OT", "t": "OT", "og": "IOL",
    "g": "IOL", "c": "IOL", "iol": "IOL", "ol": "IOL", "edge": "EDGE", "de": "EDGE", "olb": "EDGE", "dt": "IDL",
    "nt": "IDL", "idl": "IDL", "dl": "IDL", "lb": "LB", "ilb": "LB", "mlb": "LB", "cb": "CB", "db": "CB",
    "s": "S", "fs": "S", "ss": "S", "saf": "S", "k": "K", "pk": "K", "p": "P", "ls": "LS",
    # the boards' codes (Lane 317): PFF's edge and interior defender, PFN's center and nickel back
    "ed": "EDGE", "di": "IDL", "oc": "IOL", "nb": "CB",
})  # fmt: skip


_GENERIC: Final = frozenset({"ol", "dl", "db"})


def is_generic(spelling: str) -> bool:
    """A generic line or secondary word, folded to a position only for want of a specific one."""
    return spelling.split(_PAIR, maxsplit=1)[0].strip().lower() in _GENERIC


def position_group(spelling: str) -> str:
    """A source's position word or abbreviation, as one of `POSITIONS`; a pair is its first position."""
    group = _SPELLINGS.get(spelling.split(_PAIR, maxsplit=1)[0].strip().lower())
    if group is None:
        raise SchemaDriftError(f"{spelling!r} is not a position this adapter knows; the source's vocabulary changed.")
    return group
