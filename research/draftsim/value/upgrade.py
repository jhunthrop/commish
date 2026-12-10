"""TRADE VALUE IS THE UPGRADE OVER THE STARTERS (Lane 329,
docs/research/2026-12-10-nfl-draft-upgrade-value-preregistration.md; Lane 332,
docs/research/2026-12-10-nfl-draft-contract-worth-preregistration.md section 4).

Each club's holdings by position and season at trade worth (rule 2.1), the neutral club of league-median starters
(rule 2.4), and the frames that carry them with the trade terms (`trade_terms.TradeTerms`): the position premiums
`p[pos]`, applied to each holding in its veteran seasons (Lane 333 section 2), the free-agency share and, in a
rebuild club's frame, the seller rule (Lane 333 section 4).
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import replace
from statistics import median
from typing import Final

from research.draftsim.value.build import Core, core_roster
from research.draftsim.value.frame import Club, Frame, Holdings, PlayerAsset, premium_scaled, veteran_seasons
from research.draftsim.value.going import going_rate
from research.draftsim.value.target import BoardPlace, pick_values
from research.draftsim.value.teams_codes import NFLVERSE_TEAMS, POSITIONS, STARTERS
from research.draftsim.value.trade_terms import SellerRule, TradeTerms

# --- holdings and the neutral club (rules 2.1 and 2.4) ---


def veteran_flags(core: Core, player_id: str) -> tuple[bool, ...] | None:
    player = core.players.get(player_id) or core.pending.get(player_id)
    if player is None:
        return None
    return veteran_seasons(player.trade_worth_by_season, player.veteran_by_season)


def club_holdings(core: Core, premiums: Mapping[str, float]) -> dict[str, dict[str, dict[str, tuple[float, ...]]]]:
    """Per club, position and player: his held trade worth by season (held share x trade worth), premium-scaled
    in his veteran seasons, players and pending free agents alike."""
    out: dict[str, dict[str, dict[str, tuple[float, ...]]]] = {t: defaultdict(dict) for t in NFLVERSE_TEAMS}
    for p in core_roster(core, trade=True):
        if p.team in out:
            held = tuple(p.held_worth(s) for s in range(len(p.worth_by_season)))
            rate = premiums.get(p.position, 1.0)
            out[p.team][p.position][p.player_id] = premium_scaled(held, veteran_flags(core, p.player_id), rate)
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


REBUILD: Final = "rebuild"


def upgrade_frames(core: Core, board: Sequence[BoardPlace] | None, terms: TradeTerms) -> tuple[dict[str, Frame], Frame]:
    """Every club's frame under the rule (its holdings, picks by round 3's pick rule when a board is given, the
    seller rule in a rebuild club's) and the neutral one."""
    premiums, share = terms.position_premium, terms.free_agency_share
    clubs = club_holdings(core, premiums)
    plain = {team: Club(clubs.get(team, {}), premiums, share) for team in core.teams}
    rates = _read_going_rates(core, plain, terms.seller)
    frames: dict[str, Frame] = {}
    for team, pieces in core.teams.items():
        picks = pick_values(core, board, pieces.weights, pieces.need) if board else {}
        club = plain[team]
        if pieces.window == REBUILD and terms.seller is not None:
            club = replace(club, seller=terms.seller, going_rates=rates)
        frames[team] = Frame(pieces.weights, pieces.need, picks, club)
    median_holdings = median_club(clubs, len(core.neutral_weights))
    neutral = Frame(core.neutral_weights, {}, club=Club(median_holdings, premiums, share))
    return frames, neutral


def _read_going_rates(core: Core, clubs: Mapping[str, Club], seller: SellerRule | None) -> dict[str, float]:
    """Amendment A3: the going rate of every rostered player a seller rule with a floor reads, whichever club sends
    him (a pack as of a trade's date can list him on another club's books)."""
    if seller is None or not seller.going_rate_floor:
        return {}
    reader = Club(seller=seller)
    out: dict[str, float] = {}
    for pid, player in core.players.items():
        asset = player_asset_from(core, pid)
        if asset is not None and reader.seller_reads(asset):
            out[pid] = going_rate(clubs, core.neutral_weights, asset, player.team)
    return out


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
        player.trade_worth_by_season, player.veteran_by_season, player.age,
    )  # fmt: skip
