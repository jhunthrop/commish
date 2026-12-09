"""The 2027 board feeds (Lane 317): PFF's big board, ESPN's draft athletes and PFN's big board parsed from
responses recorded on 2026-12-09, every drift case raising, ESPN fetching each college once, the three
sources registered, an ingest round trip on the parity test database, and the averaging rule over boards of
different depths. Recorded responses, no network."""

import json
import os
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Final

import pytest
from sqlalchemy import Engine, select

from research.db.engine import make_engine
from research.db.schema import PROSPECTS
from research.db.url import sqlalchemy_url
from research.draftsim.boards import BoardEntry, board_sources
from research.draftsim.boards.espn import ESPN_BOARD, EspnBoard
from research.draftsim.boards.pff import PFF_BOARD, PffBoard
from research.draftsim.boards.pfn import PFN_BOARD, PfnBoard
from research.draftsim.pack import BoardListing, board_order, read_board
from research.draftsim.positions import position_group
from research.draftsim.prospects import BOARD_PREFIX, ingest_board, match_prospect
from research.errors import SchemaDriftError
from research.parity import databases
from research.pipeline.http import HttpResponse
from research.tests.nflverse_fixtures import TESTDATA

_DIR: Final = TESTDATA.parent / "draftsim"
_PFF: Final = _DIR / "pff_big_board_2027.json"
_ESPN: Final = _DIR / "espn_draft_board_2027.json"
_PFN: Final = _DIR / "pfn_big_board_2027.html"
_DRAFT: Final = 2027
_NOW: Final = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
_DATABASE: Final = "parity_test_lane317_boards"
_FIXTURE_COLLEGES: Final = 2  # Notre Dame (Moore, Carr) and Miami (Mensah)
_ESPN_LIST: Final = (
    "https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/seasons/2027/draft/athletes?limit=1000"
)


@dataclass
class _RecordedFetcher:
    """Answers each URL from its recording; an unrecorded URL is a 404."""

    bodies: Mapping[str, bytes]
    status: int = 200
    requested: list[str] = field(default_factory=list)

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> HttpResponse:
        self.requested.append(url)
        body = self.bodies.get(url)
        return HttpResponse(404, b"") if body is None else HttpResponse(self.status, body)

    def stream(self, url: str, headers: Mapping[str, str] | None = None) -> tuple[int, Iterator[bytes]]:
        raise AssertionError("a board is never streamed")


def _pff_fetcher(body: bytes | None = None, status: int = 200) -> _RecordedFetcher:
    url = f"https://www.pff.com/api/college/big_board?season={_DRAFT}&version=5"
    return _RecordedFetcher({url: _PFF.read_bytes() if body is None else body}, status)


def _pff_with(change: Mapping[str, object]) -> bytes:
    data = json.loads(_PFF.read_text())
    data["players"][0] = {**data["players"][0], **change}
    return json.dumps(data).encode()


def _espn_recording() -> dict[str, object]:
    recording: dict[str, object] = json.loads(_ESPN.read_text())
    return recording


def _espn_fetcher(recording: Mapping[str, object] | None = None) -> _RecordedFetcher:
    bodies = recording if recording is not None else _espn_recording()
    return _RecordedFetcher({url: json.dumps(body).encode() for url, body in bodies.items()})


def _pfn_fetcher(page: str | None = None) -> _RecordedFetcher:
    return _RecordedFetcher(
        {"https://www.profootballnetwork.com/nfl-draft-hq/big-board": (page or _PFN.read_text()).encode()}
    )


def _summary(entries: list[BoardEntry]) -> list[tuple[str, str, str | None, int, int | None]]:
    return sorted((e.name, e.position, e.school, e.rank, e.position_rank) for e in entries)


# ---- PFF ----


def test_pff_entries_ranks_and_position_ranks() -> None:
    board = PffBoard(_pff_fetcher(), _DRAFT)
    assert board.name == PFF_BOARD == "pff_board"
    assert _summary(board.read(_NOW)) == [
        ("Colin Simmons", "ED", "Texas", 3, 1),
        ("Darian Mensah", "QB", "Miami (FL)", 38, 3),
        ("Drew Mestemaker", "QB", "Oklahoma State", 5, 1),
        ("Dylan Stewart", "ED", "South Carolina", 4, 2),
        ("Greg Johnson", "C", "Minnesota", 39, 1),
        ("Jadan Baugh", "HB", "Florida", 12, 1),
        ("Jordan Seaton", "T", "LSU", 9, 1),
        ("Trinidad Chambliss", "QB", "Mississippi", 36, 2),
        ("Will Echoles", "DI", "Mississippi", 11, 1),
    ]


@pytest.mark.parametrize(
    "fetcher",
    [
        _pff_fetcher(status=503),
        _pff_fetcher(b"{not json"),
        _pff_fetcher(b'{"groups": []}'),
        _pff_fetcher(_pff_with({"name": None})),
        _pff_fetcher(_pff_with({"position": ""})),
        _pff_fetcher(_pff_with({"pff_rank": None})),
        _pff_fetcher(_pff_with({"pff_rank": 0})),
        _pff_fetcher(_pff_with({"position": "ROVER"})),
    ],
    ids=["status", "not-json", "no-players", "no-name", "no-position", "no-rank", "rank-zero", "unknown-position"],
)
def test_pff_drift_raises(fetcher: _RecordedFetcher) -> None:
    with pytest.raises(SchemaDriftError):
        PffBoard(fetcher, _DRAFT).read(_NOW)


# ---- ESPN ----


def test_espn_entries_and_ranks() -> None:
    board = EspnBoard(_espn_fetcher(), _DRAFT)
    assert board.name == ESPN_BOARD == "espn_board"
    assert _summary(board.read(_NOW)) == [
        ("CJ Carr", "QB", "Notre Dame", 12, 3),
        ("Darian Mensah", "QB", "Miami", 18, 4),
        ("Leonard Moore", "CB", "Notre Dame", 2, 1),
    ]


def test_espn_fetches_each_college_once_over_https() -> None:
    fetcher = _espn_fetcher()
    EspnBoard(fetcher, _DRAFT).read(_NOW)
    colleges = [url for url in fetcher.requested if "/colleges/" in url]
    assert len(colleges) == len(set(colleges)) == _FIXTURE_COLLEGES
    assert len(fetcher.requested) == 1 + 3 + _FIXTURE_COLLEGES
    assert all(url.startswith("https://") for url in fetcher.requested)


def _athlete_urls(recording: Mapping[str, object]) -> list[str]:
    return [url for url in recording if "/draft/athletes/" in url]


def _without_overall() -> dict[str, object]:
    recording = _espn_recording()
    url = _athlete_urls(recording)[0]
    athlete = dict(recording[url])  # type: ignore[call-overload]
    athlete["attributes"] = [a for a in athlete["attributes"] if a["name"] != "overall"]
    return {**recording, url: athlete}


def _two_pages() -> dict[str, object]:
    recording = _espn_recording()
    listing = dict(recording[_ESPN_LIST])  # type: ignore[call-overload]
    return {**recording, _ESPN_LIST: {**listing, "pageCount": 2}}


def _no_list() -> dict[str, object]:
    return {url: body for url, body in _espn_recording().items() if url != _ESPN_LIST}


def _no_college() -> dict[str, object]:
    return {url: body for url, body in _espn_recording().items() if "/colleges/" not in url}


@pytest.mark.parametrize(
    "recording",
    [_without_overall(), _two_pages(), _no_list(), _no_college()],
    ids=["no-overall-rank", "two-pages", "list-missing", "college-missing"],
)
def test_espn_drift_raises(recording: dict[str, object]) -> None:
    with pytest.raises(SchemaDriftError):
        EspnBoard(_espn_fetcher(recording), _DRAFT).read(_NOW)


def test_espn_athlete_without_college_has_no_school() -> None:
    recording = _espn_recording()
    url = _athlete_urls(recording)[0]
    athlete = {k: v for k, v in dict(recording[url]).items() if k != "college"}  # type: ignore[call-overload]
    entries = EspnBoard(_espn_fetcher({**recording, url: athlete}), _DRAFT).read(_NOW)
    assert [e.school for e in entries if e.name == "Leonard Moore"] == [None]


# ---- PFN ----


def test_pfn_entries_from_the_flight_data() -> None:
    board = PfnBoard(_pfn_fetcher(), _DRAFT)
    assert board.name == PFN_BOARD == "pfn_board"
    assert _summary(board.read(_NOW)) == [
        ("Anthony Boswell", "OG/OC", "Houston", 142, 4),
        ("Emmanuel Oyebadejo", "DT/EDGE", "Florida", 70, 10),
        ("Jeremiah Smith", "WR", "Ohio State", 1, 1),
        ("KJ Bolden", "SAF", "Georgia", 22, 1),
        ("Kade Pieper", "OC", "Iowa", 20, 1),
    ]


def test_pfn_wrong_year_or_missing_board_raises() -> None:
    page = _PFN.read_text()
    with pytest.raises(SchemaDriftError, match="2028"):
        PfnBoard(_pfn_fetcher(page), 2028).read(_NOW)
    with pytest.raises(SchemaDriftError):
        PfnBoard(_pfn_fetcher(page.replace("analystNames", "analysts")), _DRAFT).read(_NOW)
    with pytest.raises(SchemaDriftError):
        PfnBoard(_pfn_fetcher("<html><body>no flight data</body></html>"), _DRAFT).read(_NOW)
    with pytest.raises(SchemaDriftError):
        PfnBoard(_RecordedFetcher({}), _DRAFT).read(_NOW)


def test_positions_every_board_spells() -> None:
    assert position_group("ED") == "EDGE"
    assert position_group("DI") == "IDL"
    assert position_group("OC") == "IOL"
    assert position_group("NB") == "CB"
    assert position_group("SAF") == "S"
    assert position_group("DT/EDGE") == "IDL"
    assert position_group("OG/OC") == "IOL"
    with pytest.raises(SchemaDriftError):
        position_group("ROVER/EDGE")


def test_board_sources_names_all_three() -> None:
    sources = board_sources(_RecordedFetcher({}), _DRAFT)
    assert [s.name for s in sources] == [PFF_BOARD, ESPN_BOARD, PFN_BOARD]


# ---- the averaging rule ----


def _listings(boards: Mapping[str, Mapping[str, int]]) -> list[BoardListing]:
    return [BoardListing(source, pid, rank) for source, ranks in boards.items() for pid, rank in ranks.items()]


def test_board_order_imputes_an_absent_board() -> None:
    # short (2 deep), mid (3 deep), deep (5 deep).
    listings = _listings({
        "short": {"x": 1, "y": 2},
        "mid": {"y": 1, "x": 2, "z": 3},
        "deep": {"x": 1, "z": 2, "y": 3, "w": 4, "v": 5},
    })  # fmt: skip
    names = {p: p.upper() for p in "xyzwv"}
    order = board_order(listings, names)
    # z: short imputed max(3, 2.5) = 3, so (3 + 3 + 2) / 3; w and v are too deep for the short boards to speak.
    assert order == [("x", pytest.approx(4 / 3)), ("y", 2.0), ("z", pytest.approx(8 / 3)), ("w", 4.0), ("v", 5.0)]


def test_a_short_board_he_would_have_made_counts_against_him() -> None:
    listings = _listings({"short": {"a": 1, "b": 2}, "deep": {"c": 1, "a": 2, "b": 3, "d": 4}})
    order = dict(board_order(listings, {p: p for p in "abcd"}))
    # c tops the deep board but is absent from a 2-deep board: imputed max(3, 1) = 3.
    assert (order["c"], order["d"]) == (2.0, 4.0)


def test_ties_break_by_best_single_rank_then_name() -> None:
    listings = _listings({"one": {"p": 1, "q": 3, "r": 2, "s": 4}, "two": {"p": 3, "q": 1, "r": 2, "s": 4}})
    names = {"p": "Zed", "q": "Abe", "r": "Mid", "s": "Lone"}
    assert [pid for pid, _ in board_order(listings, names)] == ["q", "p", "r", "s"]


# ---- the database round trips ----


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    if "PARITY_DATABASE_URL" not in os.environ:
        pytest.skip("needs a Postgres for scratch databases")
    built = make_engine(sqlalchemy_url(databases.build_with_alembic(_DATABASE)))
    try:
        yield built
    finally:
        built.dispose()
        databases.drop(_DATABASE)


def test_an_unmatched_pff_entry_becomes_a_board_prospect(engine: Engine) -> None:
    with engine.begin() as conn:
        result = ingest_board(conn, PffBoard(_pff_fetcher(), _DRAFT), _DRAFT, _NOW)
        ids = set(conn.execute(select(PROSPECTS.c.prospect_id).where(PROSPECTS.c.draft_year == _DRAFT)).scalars())
        simmons = conn.execute(select(PROSPECTS).where(PROSPECTS.c.name == "Colin Simmons")).one()
    assert (result.written, result.unmatched) == (9, 9)
    assert all(pid.startswith(BOARD_PREFIX) for pid in ids)
    assert (simmons.prospect_id, simmons.position, simmons.source_position) == (
        "board:2027:colin simmons:texas",
        "EDGE",
        "ED",
    )


def test_espn_matches_pff_through_the_school_spelling(engine: Engine) -> None:
    with engine.begin() as conn:
        ingest_board(conn, PffBoard(_pff_fetcher(), _DRAFT), _DRAFT, _NOW)
        result = ingest_board(conn, EspnBoard(_espn_fetcher(), _DRAFT), _DRAFT, _NOW)
        mensah = match_prospect(conn, BoardEntry("Darian Mensah", "QB", "Miami", 18), _DRAFT)
    # Mensah is "Miami (FL)" on PFF and "Miami" on ESPN; Moore and Carr are on no PFF fixture row.
    assert (result.written, result.unmatched) == (3, 2)
    assert mensah == "board:2027:darian mensah:miami"


def test_a_transfer_matches_on_name_and_position(engine: Engine) -> None:
    with engine.begin() as conn:
        ingest_board(conn, PffBoard(_pff_fetcher(), _DRAFT), _DRAFT, _NOW)
        moved = match_prospect(conn, BoardEntry("Jordan Seaton", "OT", "Colorado", 16), _DRAFT)
        other = match_prospect(conn, BoardEntry("Jordan Seaton", "WR", "Colorado", 16), _DRAFT)
    assert moved == "board:2027:jordan seaton:lsu"
    assert other is None


@dataclass
class _Board:
    name: str
    entries: list[BoardEntry]

    def read(self, now: datetime) -> list[BoardEntry]:
        return self.entries


def _entry(name: str, rank: int) -> BoardEntry:
    return BoardEntry(name, "WR", f"{name} State", rank)


def test_read_board_averages_the_latest_read_of_each_board(engine: Engine) -> None:
    year, day = 2031, _NOW
    with engine.begin() as conn:
        # Yesterday's short board listed Gone; today's does not, so his short rank is imputed.
        ingest_board(conn, _Board("t_short", [_entry("Gone", 1), _entry("Ace", 2)]), year, day - timedelta(days=1))
        ingest_board(conn, _Board("t_short", [_entry("Ace", 1), _entry("Bee", 2)]), year, day)
        ingest_board(conn, _Board("t_mid", [_entry("Bee", 1), _entry("Ace", 2), _entry("Cee", 3)]), year, day)
        deep = [_entry(n, r) for r, n in enumerate(("Ace", "Cee", "Bee", "Gone", "Lone"), start=1)]
        ingest_board(conn, _Board("t_deep", deep), year, day)
        board = read_board(conn, year, day)
        yesterday = read_board(conn, year, day - timedelta(days=1))
    # Gone: deep 4, short imputed max(3, 4), mid imputed max(4, 4); Lone: deep 5, the rest imputed 5.
    assert [(p.name, p.board_rank, p.position_rank) for p in board] == [
        ("Ace", 1, 1),
        ("Bee", 2, 2),
        ("Cee", 3, 3),
        ("Gone", 4, 4),
        ("Lone", 5, 5),
    ]
    assert [p.name for p in yesterday] == ["Gone", "Ace"]
