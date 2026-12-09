"""THE LEAGUE CAP PER SEASON, DERIVED FROM THE CONTRACT LINES (Lane 311), into `nfl_cap_league`.

Each cap line carries its share of that season's cap (`cap_percent`, a fraction rounded to three places), so
`cap_number / cap_percent` is that season's cap as the line saw it. The median over the season's large lines
(at least `MIN_CAP_SHARE` of the cap, where the rounding is under 1%) is the season's cap. A season with fewer
than `MIN_LINES` such lines is not derived. Seasons OverTheCap projects (the next two) come out the same way.
"""

import statistics
from collections import defaultdict
from collections.abc import Iterable
from decimal import Decimal
from typing import Final

from sqlalchemy import Connection, select

from research.db.schema import NFL_CAP_LEAGUE, NFL_CONTRACT_YEARS
from research.pipeline.table_writes import replace_rows

MIN_CAP_SHARE: Final = 0.05
MIN_LINES: Final = 5
CAP_SOURCE: Final = "nflverse_contracts_cap_percent"
_CENT: Final = Decimal("0.01")

type CapLine = tuple[int, Decimal, float]


def league_cap_from_lines(lines: Iterable[CapLine]) -> dict[int, tuple[Decimal, int]]:
    """Season to (cap, lines used) from (season, cap_number, cap_percent) lines."""
    implied: dict[int, list[Decimal]] = defaultdict(list)
    for season, cap_number, cap_percent in lines:
        if cap_percent >= MIN_CAP_SHARE and cap_number > 0:
            implied[season].append(cap_number / Decimal(str(cap_percent)))
    return {
        season: (statistics.median(values).quantize(_CENT), len(values))
        for season, values in sorted(implied.items())
        if len(values) >= MIN_LINES
    }


def derive_league_cap(conn: Connection) -> dict[int, Decimal]:
    rows = conn.execute(
        select(NFL_CONTRACT_YEARS.c.season, NFL_CONTRACT_YEARS.c.cap_number, NFL_CONTRACT_YEARS.c.cap_percent).where(
            NFL_CONTRACT_YEARS.c.cap_percent.is_not(None)
        )
    ).all()
    caps = league_cap_from_lines((int(r.season), Decimal(r.cap_number), float(r.cap_percent)) for r in rows)
    replace_rows(
        conn,
        NFL_CAP_LEAGUE,
        [
            {"season": season, "cap": cap, "derived": True, "source": CAP_SOURCE, "lines": used}
            for season, (cap, used) in caps.items()
        ],
    )
    return {season: cap for season, (cap, _) in caps.items()}
