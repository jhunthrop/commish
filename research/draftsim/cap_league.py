"""THE LEAGUE CAP PER SEASON, DERIVED FROM THE CONTRACT LINES (Lane 311), into `nfl_cap_league`.

Each cap line carries its share of its CLUB's adjusted cap that season (`cap_percent`, rounded to three
places; the adjusted cap includes the club's rollover), so `cap_number / cap_percent` is that club's cap as
the line saw it. A club's implied cap is the median over its lines of at least `MIN_CAP_SHARE` (where the
rounding is a few percent at most). Rollover only raises a club's cap, so the clubs with the least of it sit
at the league cap: the season's cap is the `LEAGUE_QUANTILE` quantile of the clubs' implied caps.

The line floor and the quantile were chosen by Lane 312 on 2026-12-09 from a grid (floors 1, 3 and 5%,
quantiles 0 to 0.5, and the all-lines median) against the league's announced caps 2013 to 2025: 5% and 0.15
match best (mean absolute error 0.50%, at most 1.23%, against 0.60% and 1.65% for 3% and 0.1). Per-season
errors are in docs/research/2026-12-09-nfl-draft-value-round2-results.md. The announced figures are used
only in that check and never here. A season with fewer than `MIN_CLUBS` clubs implied is not derived.
Seasons OverTheCap projects (the next two) come out the same way.
"""

import statistics
from collections import defaultdict
from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Final

from sqlalchemy import Connection, select

from research.db.schema import NFL_CAP_LEAGUE, NFL_CONTRACT_YEARS
from research.pipeline.table_writes import replace_rows

MIN_CAP_SHARE: Final = 0.05
MIN_CLUBS: Final = 8
LEAGUE_QUANTILE: Final = Decimal("0.15")
CAP_SOURCE: Final = "nflverse_contracts_cap_percent"
_CENT: Final = Decimal("0.01")

type CapLine = tuple[int, str, Decimal, float]


def quantile(values: Sequence[Decimal], q: Decimal) -> Decimal:
    """The `q` quantile with linear interpolation between order statistics (Postgres' percentile_cont)."""
    ordered = sorted(values)
    position = q * (len(ordered) - 1)
    below = int(position)
    above = min(below + 1, len(ordered) - 1)
    return ordered[below] + (ordered[above] - ordered[below]) * (position - below)


def league_cap_from_lines(lines: Iterable[CapLine]) -> dict[int, tuple[Decimal, int]]:
    """Season to (cap, clubs implied) from (season, club, cap_number, cap_percent) lines."""
    implied: dict[int, dict[str, list[Decimal]]] = defaultdict(lambda: defaultdict(list))
    for season, club, cap_number, cap_percent in lines:
        if cap_percent >= MIN_CAP_SHARE and cap_number > 0:
            implied[season][club].append(cap_number / Decimal(str(cap_percent)))
    caps: dict[int, tuple[Decimal, int]] = {}
    for season, clubs in sorted(implied.items()):
        if len(clubs) >= MIN_CLUBS:
            medians = [statistics.median(values) for values in clubs.values()]
            caps[season] = (quantile(medians, LEAGUE_QUANTILE).quantize(_CENT), len(clubs))
    return caps


def derive_league_cap(conn: Connection) -> dict[int, Decimal]:
    rows = conn.execute(
        select(
            NFL_CONTRACT_YEARS.c.season,
            NFL_CONTRACT_YEARS.c.team,
            NFL_CONTRACT_YEARS.c.cap_number,
            NFL_CONTRACT_YEARS.c.cap_percent,
        ).where(NFL_CONTRACT_YEARS.c.cap_percent.is_not(None))
    ).all()
    caps = league_cap_from_lines(
        (int(r.season), str(r.team), Decimal(r.cap_number), float(r.cap_percent)) for r in rows
    )
    replace_rows(
        conn,
        NFL_CAP_LEAGUE,
        [
            {"season": season, "cap": cap, "derived": True, "source": CAP_SOURCE, "clubs": clubs}
            for season, (cap, clubs) in caps.items()
        ],
    )
    return {season: cap for season, (cap, _) in caps.items()}
