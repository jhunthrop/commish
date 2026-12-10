"""PROSPECTS AND THEIR BOARD RANKS (Lane 311), into `prospects` and `prospect_board_ranks`.

College Football Data gives each past draft's picks with the pre-draft ranking they carried
(`preDraftRanking`, `preDraftPositionRanking`, `preDraftGrade`): those become `cfbd:<collegeAthleteId>`
prospects and `cfbd_predraft` ranks read on the eve of that draft, the board history the pick model is tested
against. A pick with no college id is skipped and counted; one with no ranking is a prospect with no rank.

A board (`research.draftsim.boards`) is read whole each day: an entry matches a prospect of its draft year by
normalised name (case, punctuation and suffixes such as Jr. and III dropped) and school, and by position when
several share them. Schools are compared as College Football Data spells them (`Miami (FL)` is `Miami`,
`Mississippi` is `Ole Miss`, `USF` is `South Florida`: the spellings the boards disagreed on, 2026-12-09). A
name and position that match exactly one prospect at another school is a transfer and matches him (Lane 317).
An entry that matches none becomes a `board:` prospect and is counted as unmatched. Ranks are one row per source, prospect and day: a second read on a day replaces that day's.

A board prospect's position is settled over the day's boards (Lane 326, `settle_positions`): each board that
lists him votes its label, a generic `OL`, `DL` or `DB` only when no board is specific, and a tie goes to ESPN,
then Pro Football Network, then PFF. PFF labels a college tackle who projects inside as a tackle, where ESPN and
PFN call him a guard; before this, the first board read (PFF) named every board prospect's position.
"""

import re
import unicodedata
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from types import MappingProxyType
from typing import Final

from sqlalchemy import Connection, delete, select, update

from research.db.schema import PROSPECT_BOARD_RANKS, PROSPECTS
from research.draftsim.boards import BoardEntry, BoardSource
from research.draftsim.boards.espn import ESPN_BOARD
from research.draftsim.boards.pff import PFF_BOARD
from research.draftsim.boards.pfn import PFN_BOARD
from research.draftsim.cfbd import CfbdClient, CfbdPick
from research.draftsim.positions import is_generic, position_group
from research.errors import ConfigurationError
from research.pipeline.table_writes import insert_rows, upsert_rows

CFBD_PREDRAFT_SOURCE: Final = "cfbd_predraft"
CFBD_PREFIX: Final = "cfbd:"
BOARD_PREFIX: Final = "board:"
_SUFFIXES: Final = frozenset({"jr", "sr", "ii", "iii", "iv", "v"})
_NOT_WORD: Final = re.compile(r"[^a-z0-9 ]+")
# A board's school spelling, normalised, to College Football Data's, normalised.
_SCHOOL_SPELLINGS: Final = MappingProxyType({"miami fl": "miami", "mississippi": "ole miss", "usf": "south florida"})
# A tied vote on a prospect's position goes to the first of these boards that lists him: ESPN and PFN label the
# position he projects to in the league, PFF the one he played in college.
POSITION_TIEBREAK: Final = (ESPN_BOARD, PFN_BOARD, PFF_BOARD)

# The first day of each NFL draft, as the league held it. A rank read on the eve is the board before picks.
DRAFT_FIRST_DAYS: Final = MappingProxyType({
    2000: date(2000, 4, 15), 2001: date(2001, 4, 21), 2002: date(2002, 4, 20), 2003: date(2003, 4, 26),
    2004: date(2004, 4, 24), 2005: date(2005, 4, 23), 2006: date(2006, 4, 29), 2007: date(2007, 4, 28),
    2008: date(2008, 4, 26), 2009: date(2009, 4, 25), 2010: date(2010, 4, 22), 2011: date(2011, 4, 28),
    2012: date(2012, 4, 26), 2013: date(2013, 4, 25), 2014: date(2014, 5, 8), 2015: date(2015, 4, 30),
    2016: date(2016, 4, 28), 2017: date(2017, 4, 27), 2018: date(2018, 4, 26), 2019: date(2019, 4, 25),
    2020: date(2020, 4, 23), 2021: date(2021, 4, 29), 2022: date(2022, 4, 28), 2023: date(2023, 4, 27),
    2024: date(2024, 4, 25), 2025: date(2025, 4, 24), 2026: date(2026, 4, 23),
})  # fmt: skip


def draft_eve(draft_year: int) -> date:
    first_day = DRAFT_FIRST_DAYS.get(draft_year)
    if first_day is None:
        raise ConfigurationError(f"the {draft_year} draft's first day is not in DRAFT_FIRST_DAYS; add it.")
    return first_day - timedelta(days=1)


def normalised(text: str | None) -> str:
    """Lower case, accents and punctuation gone, suffixes (Jr., III) dropped, single spaces."""
    if text is None:
        return ""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    words = _NOT_WORD.sub("", plain.replace("-", " ")).split()
    return " ".join(word for word in words if word not in _SUFFIXES)


def school_key(school: str | None) -> str:
    """A school as the matcher compares it: normalised, then folded to College Football Data's spelling."""
    plain = normalised(school)
    return _SCHOOL_SPELLINGS.get(plain, plain)


@dataclass(frozen=True)
class ProspectIngest:
    prospects: int
    ranks: int
    skipped: int


@dataclass(frozen=True)
class BoardIngest:
    written: int
    unmatched: int
    labels: Mapping[str, str] = MappingProxyType({})  # each listed prospect's position, as this board spells it


def _prospect_row(pick: CfbdPick, draft_year: int, now: datetime) -> dict[str, object] | None:
    athlete, name, position = pick.get("collegeAthleteId"), pick.get("name"), pick.get("position")
    if not isinstance(athlete, int) or not isinstance(name, str) or not isinstance(position, str):
        return None
    school = pick.get("collegeTeam")
    return {
        "prospect_id": f"{CFBD_PREFIX}{athlete}",
        "name": name.strip(),
        "position": position_group(position),
        "source_position": position,
        "school": school.strip() if isinstance(school, str) else None,
        "class_year": None,
        "cfb_player_id": str(athlete),
        "draft_year": draft_year,
        "as_of": now,
    }


def _whole(value: object) -> int | None:
    return value if isinstance(value, int) and value >= 1 else None


def ingest_cfbd_prospects(conn: Connection, client: CfbdClient, draft_year: int, now: datetime) -> ProspectIngest:
    """One past draft's picks as prospects, with their pre-draft ranks read on the draft's eve."""
    picks = client.draft_picks(draft_year)
    prospects: dict[str, dict[str, object]] = {}
    ranks: list[dict[str, object]] = []
    skipped = 0
    for pick in picks:
        row = _prospect_row(pick, draft_year, now)
        if row is None:
            skipped += 1
            continue
        prospects[str(row["prospect_id"])] = row
        rank = _whole(pick.get("preDraftRanking"))
        if rank is not None:
            grade = pick.get("preDraftGrade")
            ranks.append(
                {
                    "source": CFBD_PREDRAFT_SOURCE,
                    "prospect_id": row["prospect_id"],
                    "read_on": draft_eve(draft_year),
                    "rank": rank,
                    "position_rank": _whole(pick.get("preDraftPositionRanking")),
                    "grade": float(grade) if isinstance(grade, int | float) else None,
                }
            )
    upsert_rows(conn, PROSPECTS, list(prospects.values()))
    unique_ranks = list({str(r["prospect_id"]): r for r in ranks}.values())
    if unique_ranks:
        upsert_rows(conn, PROSPECT_BOARD_RANKS, unique_ranks)
    return ProspectIngest(prospects=len(prospects), ranks=len(unique_ranks), skipped=skipped)


@dataclass(frozen=True)
class _Known:
    prospect_id: str
    name: str
    school: str
    position: str


def _known(conn: Connection, draft_year: int) -> list[_Known]:
    rows = conn.execute(
        select(PROSPECTS.c.prospect_id, PROSPECTS.c.name, PROSPECTS.c.school, PROSPECTS.c.position).where(
            PROSPECTS.c.draft_year == draft_year
        )
    ).all()
    return [_Known(r.prospect_id, normalised(r.name), school_key(r.school), r.position) for r in rows]


def _match(known: Sequence[_Known], entry: BoardEntry) -> str | None:
    name, school, position = normalised(entry.name), school_key(entry.school), position_group(entry.position)
    same_name = [k for k in known if k.name == name]
    for narrowed in (
        [k for k in same_name if k.school == school and k.position == position],
        [k for k in same_name if k.school == school],
        [k for k in same_name if k.position == position],
    ):
        if len(narrowed) == 1:
            return narrowed[0].prospect_id
    return None


def board_prospect_id(entry: BoardEntry, draft_year: int) -> str:
    return f"{BOARD_PREFIX}{draft_year}:{normalised(entry.name)}:{school_key(entry.school)}"


def match_prospect(conn: Connection, entry: BoardEntry, draft_year: int) -> str | None:
    """The prospect of `draft_year` the entry names, or None when no prospect matches it."""
    return _match(_known(conn, draft_year), entry)


def _new_prospect(entry: BoardEntry, draft_year: int, now: datetime) -> dict[str, object]:
    return {
        "prospect_id": board_prospect_id(entry, draft_year),
        "name": entry.name.strip(),
        "position": position_group(entry.position),
        "source_position": entry.position,
        "school": entry.school,
        "class_year": None,
        "cfb_player_id": None,
        "draft_year": draft_year,
        "as_of": now,
    }


def ingest_board(conn: Connection, source: BoardSource, draft_year: int, now: datetime) -> BoardIngest:
    """Today's read of one board: every entry matched (or created) and ranked for `now`'s day."""
    entries = source.read(now)
    known = _known(conn, draft_year)
    created: dict[str, dict[str, object]] = {}
    ranks: dict[str, dict[str, object]] = {}
    labels: dict[str, str] = {}
    for entry in entries:
        prospect_id = _match(known, entry)
        if prospect_id is None:
            prospect = _new_prospect(entry, draft_year, now)
            prospect_id = str(prospect["prospect_id"])
            created[prospect_id] = prospect
        labels.setdefault(prospect_id, entry.position)
        ranks.setdefault(
            prospect_id,
            {
                "source": source.name,
                "prospect_id": prospect_id,
                "read_on": now.date(),
                "rank": entry.rank,
                "position_rank": entry.position_rank,
                "grade": None,
            },
        )
    if created:
        upsert_rows(conn, PROSPECTS, list(created.values()))
    conn.execute(
        delete(PROSPECT_BOARD_RANKS).where(
            PROSPECT_BOARD_RANKS.c.source == source.name, PROSPECT_BOARD_RANKS.c.read_on == now.date()
        )
    )
    insert_rows(conn, PROSPECT_BOARD_RANKS, list(ranks.values()))
    return BoardIngest(written=len(ranks), unmatched=len(created), labels=labels)


def settled_position(labels: Mapping[str, str]) -> tuple[str, str]:
    """The position the boards' labels (board name to spelling) settle on, and the spelling that names it."""
    specific = {board: spelling for board, spelling in labels.items() if not is_generic(spelling)}
    voting = specific or dict(labels)
    votes = Counter(position_group(spelling) for spelling in voting.values())
    top = max(votes.values())
    leaders = {position for position, n in votes.items() if n == top}
    order = [*(b for b in POSITION_TIEBREAK if b in voting), *sorted(b for b in voting if b not in POSITION_TIEBREAK)]
    board = next(b for b in order if position_group(voting[b]) in leaders)
    return position_group(voting[board]), voting[board]


def settle_positions(conn: Connection, labels: Mapping[str, Mapping[str, str]]) -> int:
    """Each board prospect's position from every board's label for him (prospect to board to spelling); returns
    how many changed."""
    changed = 0
    for prospect_id, by_board in labels.items():
        if not prospect_id.startswith(BOARD_PREFIX) or not by_board:
            continue
        position, spelling = settled_position(by_board)
        result = conn.execute(
            update(PROSPECTS)
            .where(PROSPECTS.c.prospect_id == prospect_id, PROSPECTS.c.position != position)
            .values(position=position, source_position=spelling)
        )
        changed += result.rowcount
    return changed
