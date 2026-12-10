"""THE FREE-AGENCY SHARE (Lane 331, docs/research/2026-12-10-nfl-draft-wins-worth-preregistration.md 2.5).

`φ`: over 2016 to 2025, the dollars clubs spent on veterans signed from April 1 to September 30 over the cap
space clubs held on April 1. The store holds no signing dates, so the signings come from ESPN's public
transactions feed (dated rows of free text), each named player matched to the store's contract signed that year
by that club. Fit once by `--task free-agency-share`; the result is carried as `FREE_AGENCY_SHARE` in `money.py`.
"""

import json
import re
import unicodedata
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final

from research.draftsim.value.load import ContractView
from research.draftsim.value.teams_codes import NFLVERSE_TEAMS, current_team_code
from research.pipeline.http import Fetcher

FIRST_SEASON: Final = 2016
LAST_SEASON: Final = 2025
WINDOW: Final = ((4, 1), (9, 30))
FEED: Final = (
    "https://site.api.espn.com/apis/site/v2/sports/football/nfl/transactions?season={year}&limit=1000&page={page}"
)
SIGNING: Final = re.compile(r"^(signed|re-signed|agreed to terms)\b", re.IGNORECASE)
VERB: Final = re.compile(
    r"\b(signed|re-signed|agreed to terms|released|waived|placed|activated|claimed|traded|acquired|promoted|"
    r"elevated|reinstated|designated|terminated|suspended|recalled|exercised|declined|announced|named|hired|"
    r"fired|restructured|converted|removed|matched|tendered|assigned)\b",
    re.IGNORECASE,
)
EXCLUDED: Final = re.compile(r"extension|reserve/future|practice squad|rookie|draft pick|futures", re.IGNORECASE)
POSITION_TOKENS: Final = "QB|RB|FB|WR|TE|OL|OT|T|G|C|DL|DE|DT|NT|LB|OLB|ILB|MLB|DB|CB|S|SS|FS|K|PK|P|LS|EDGE|ATH"
MENTION: Final = re.compile(
    rf"\b(?:{POSITION_TOKENS})\s+((?:[A-Z][\w'.\-]*|St\.|de|van|von|del)(?:\s+(?:[A-Z][\w'.\-]*|St\.|de|van|von|del))*)"
)
_ESPN_CODES: Final = {"WSH": "WAS", "LAR": "LA"}
_SUFFIXES: Final = frozenset({"jr", "sr", "ii", "iii", "iv", "v"})


def normalized(name: str) -> str:
    """Lowercase letters only, accents and suffixes dropped."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    words = [re.sub(r"[^a-z]", "", w.lower()) for w in plain.split()]
    return "".join(w for w in words if w and w not in _SUFFIXES)


@dataclass(frozen=True)
class Signing:
    day: date
    team: str
    name: str


def signings(rows: Sequence[Mapping[str, Any]]) -> list[Signing]:
    """Every player a row signs: each mention governed by a signing verb, its clause naming no exclusion."""
    out: list[Signing] = []
    for row in rows:
        text = str(row.get("description") or "")
        team = current_team_code(_ESPN_CODES.get(str(row["team"]["abbreviation"]), str(row["team"]["abbreviation"])))
        day = date.fromisoformat(str(row["date"])[:10])
        verbs = list(VERB.finditer(text))
        for i, verb in enumerate(verbs):
            if not SIGNING.match(verb.group(0)):
                continue
            end = verbs[i + 1].start() if i + 1 < len(verbs) else len(text)
            clause = text[verb.start() : end]
            if EXCLUDED.search(clause):
                continue
            out.extend(Signing(day, team, m.group(1).rstrip(".")) for m in MENTION.finditer(clause))
    return out


def in_window(day: date, season: int) -> bool:
    (m0, d0), (m1, d1) = WINDOW
    return date(season, m0, d0) <= day <= date(season, m1, d1)


def fetch_year(fetcher: Fetcher, year: int, cache: Path) -> list[dict[str, Any]]:
    """Every row of a calendar year, cached as one JSON file per year."""
    path = cache / f"espn-transactions-{year}.json"
    if path.exists():
        rows: list[dict[str, Any]] = json.loads(path.read_text())
        return rows
    rows, page, pages = [], 1, 1
    while page <= pages:
        response = fetcher.get(FEED.format(year=year, page=page))
        if not response.ok:
            raise ValueError(f"the transactions feed answered {response.status} for {year} page {page}.")
        payload = json.loads(response.text())
        rows.extend(payload.get("transactions", []))
        pages = int(payload.get("pageCount", 1))
        page += 1
    cache.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows))
    return rows


def _latest_in_force(contracts: Sequence[ContractView], season: int) -> Iterator[ContractView]:
    best: dict[str, ContractView] = {}
    for contract in contracts:
        line = contract.lines.get(season)
        if contract.year_signed > season or line is None or line.void:
            continue
        held = best.get(contract.key)
        if held is None or (contract.year_signed, contract.apy) > (held.year_signed, held.apy):
            best[contract.key] = contract
    return iter(best.values())


@dataclass(frozen=True)
class SeasonShare:
    season: int
    read: int
    matched: int
    veteran_dollars: float
    space: float

    def payload(self) -> dict[str, Any]:
        return {"season": self.season, "signings_read": self.read, "matched": self.matched,
                "veteran_dollars": round(self.veteran_dollars), "space": round(self.space)}  # fmt: skip


def season_share(  # noqa: PLR0913 - one season's reads
    season: int,
    rows: Sequence[Mapping[str, Any]],
    contracts: Sequence[ContractView],
    cap: float,
    *,
    first_season: Mapping[str, int],
    is_veteran: Callable[[ContractView, Mapping[str, int]], bool],
) -> SeasonShare:
    """One season: the after-April 1 veteran dollars and the clubs' April 1 cap space."""
    window = [s for s in signings(rows) if in_window(s.day, season)]
    by_key = {(normalized(c.name), c.team): c for c in contracts if c.year_signed == season}
    matched = {by_key[k].contract_id: by_key[k] for s in window if (k := (normalized(s.name), s.team)) in by_key}
    dollars = sum(
        c.lines[season].cap_number
        for c in matched.values()
        if season in c.lines and not c.lines[season].void and is_veteran(c, first_season)
    )
    committed: dict[str, float] = {}
    for contract in _latest_in_force(contracts, season):
        if contract.contract_id in matched or contract.draft_year == season:
            continue
        if contract.draft_year is None and first_season.get(contract.key) == season:
            continue
        line = contract.lines[season]
        committed[line.team] = committed.get(line.team, 0.0) + line.cap_number
    space = sum(max(0.0, cap - committed.get(team, 0.0)) for team in NFLVERSE_TEAMS)
    return SeasonShare(season, len(window), len(matched), dollars, space)


def share_of(seasons: Sequence[SeasonShare]) -> float:
    space = sum(s.space for s in seasons)
    return round(min(1.0, max(0.0, sum(s.veteran_dollars for s in seasons) / space)), 4) if space > 0 else 1.0


def fit_share(  # noqa: PLR0913 - the feed, its cache and the store's reads
    fetcher: Fetcher,
    cache: Path,
    contracts: Sequence[ContractView],
    caps: Mapping[int, float],
    *,
    first_season: Mapping[str, int],
    is_veteran: Callable[[ContractView, Mapping[str, int]], bool],
) -> dict[str, Any]:
    """φ over 2016 to 2025 with each season's counts."""
    seasons = [
        season_share(
            year,
            fetch_year(fetcher, year, cache),
            contracts,
            caps[year],
            first_season=first_season,
            is_veteran=is_veteran,
        )
        for year in range(FIRST_SEASON, LAST_SEASON + 1)
    ]
    return {"free_agency_share": share_of(seasons), "seasons": [s.payload() for s in seasons]}
