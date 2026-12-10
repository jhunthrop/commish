"""TRADE VALUE IS THE UPGRADE OVER THE STARTERS (Lane 329,
docs/research/2026-12-10-nfl-draft-upgrade-value-preregistration.md; Lane 332,
docs/research/2026-12-10-nfl-draft-contract-worth-preregistration.md section 4).

Each club's holdings by position and season at trade worth (rule 2.1), the neutral club of league-median starters
(rule 2.4), and the frames that carry them with the position premiums `p[pos]` and the free-agency share.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from statistics import median

from research.draftsim.value.build import Core, core_roster
from research.draftsim.value.frame import Club, Frame, Holdings, PlayerAsset
from research.draftsim.value.money import FREE_AGENCY_SHARE
from research.draftsim.value.target import BoardPlace, pick_values
from research.draftsim.value.teams_codes import NFLVERSE_TEAMS, POSITIONS, STARTERS

# --- holdings and the neutral club (rules 2.1 and 2.4) ---


def club_holdings(core: Core) -> dict[str, dict[str, dict[str, tuple[float, ...]]]]:
    """Per club, position and player: his held trade worth by season (held share x trade worth), players and
    pending free agents alike."""
    out: dict[str, dict[str, dict[str, tuple[float, ...]]]] = {t: defaultdict(dict) for t in NFLVERSE_TEAMS}
    for p in core_roster(core, trade=True):
        if p.team in out:
            out[p.team][p.position][p.player_id] = tuple(p.held_worth(s) for s in range(len(p.worth_by_season)))
    return {team: dict(by_pos) for team, by_pos in out.items()}


def median_club(clubs: Mapping[str, Mapping[str, Mapping[str, tuple[float, ...]]]], horizon: int) -> Holdings:
    """Rule 2.4: per position, `k` entries, slot `i` holding the median over the clubs of each club's `i`-th
    largest holding in each season (0 when it holds fewer)."""
    out: dict[str, dict[str, tuple[float, ...]]] = {}
    for pos in POSITIONS:
        k = STARTERS[pos]
        columns: list[list[float]] = [[0.0] * horizon for _ in range(k)]
        for s in range(horizon):
            ranked = [
                sorted((v[s] for v in clubs[team].get(pos, {}).values()), reverse=True) + [0.0] * k for team in clubs
            ]
            for i in range(k):
                columns[i][s] = float(median(r[i] for r in ranked))
        out[pos] = {f"median:{pos}:{i + 1}": tuple(columns[i]) for i in range(k)}
    return out


def upgrade_frames(
    core: Core,
    board: Sequence[BoardPlace] | None,
    premiums: Mapping[str, float],
    free_agency_share: float = FREE_AGENCY_SHARE,
) -> tuple[dict[str, Frame], Frame]:
    """Every club's frame under the rule (its holdings, picks by round 3's pick rule when a board is given) and
    the neutral one."""
    clubs = club_holdings(core)
    frames: dict[str, Frame] = {}
    for team, pieces in core.teams.items():
        picks = pick_values(core, board, pieces.weights, pieces.need) if board else {}
        club = Club(clubs.get(team, {}), premiums, free_agency_share)
        frames[team] = Frame(pieces.weights, pieces.need, picks, club)
    median_holdings = median_club(clubs, len(core.neutral_weights))
    neutral = Frame(core.neutral_weights, {}, club=Club(median_holdings, premiums, free_agency_share))
    return frames, neutral


def player_asset_from(core: Core, player_id: str) -> PlayerAsset | None:
    """A rostered player as a trade asset with his re-sign rights."""
    player = core.players.get(player_id)
    if player is None:
        return None
    resign = core.resigns.get(player_id)
    lines = player.lines
    seasons = core.fits.seasons
    return PlayerAsset(
        player.player_id, player.position, player.worth_by_season,
        tuple(line.cap_number if line else 0.0 for line in lines),
        tuple(line.prorated_bonus if line else 0.0 for line in lines),
        player.covered, player.bonus_after_horizon,
        resign.probability if resign else 0.0, resign.expected_apy if resign else 0.0,
        tuple(seasons.index(s) for s in resign.seasons if s in seasons) if resign else (),
        player.trade_worth_by_season,
    )  # fmt: skip
