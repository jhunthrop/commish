"""THE NFL MOCK DRAFT'S DATA FOUNDATION (revision 0028, Lane 311): contracts and their per-season cap lines,
the league cap and the rookie scale derived from them, past drafts with their outcomes, the combine, every
trade since 2002, the pick rulings, who owns each pick, and the prospects with their board ranks.

Money is whole dollars to the cent (`numeric(12,2)`; the league cap `numeric(14,2)`). Team codes are
nflverse's current 32 (`LA`, `LV`, `LAC`, `WAS`): a franchise that moved is stored under today's code.

Current-state tables (each ingest replaces or upserts the file as it now stands, `as_of`/`read_at` the pass
that read it; an earlier state is gone): `nfl_contracts`, `nfl_contract_years`, `nfl_draft_outcomes`,
`nfl_combine`, `nfl_trades`, `prospects`. Derived tables, recomputed whole from the rows above:
`nfl_cap_league`, `nfl_rookie_scale`, `nfl_pick_ownership`. Append-only: `prospect_board_ranks` (one row per
source, prospect and day; a same-day re-read replaces that day's rank) and `nfl_pick_rulings` (seeded by
migration with cited public rulings only).
"""

from typing import Final

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Double,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    Table,
    Text,
)

from research.db.schema._base import METADATA, RESEARCH_SCHEMA, one_of, recorded_at

DOLLARS: Final = Numeric(12, 2)
LEAGUE_DOLLARS: Final = Numeric(14, 2)
TRADE_ASSET_KINDS: Final = ("player", "pick")
PICK_RULING_KINDS: Final = ("forfeited", "compensatory")

NFL_CONTRACTS: Final = Table(
    "nfl_contracts",
    METADATA,
    # `<otc_id>:<year_signed>:<team>:<n>`, n the contract's ordinal among the player's contracts signed with
    # that team that year (a franchise tag and an extension in one year), the longest and largest first.
    Column("contract_id", Text, primary_key=True),
    # gsis id; NULL for a player the source gives none (undrafted, practice squad). Not a foreign key.
    Column("player_id", Text),
    Column("otc_id", Integer, nullable=False),
    Column("player_name", Text, nullable=False),
    Column("position", Text, nullable=False),
    # The club holding the contract (the last of a traded contract's clubs), today's code.
    Column("team", Text, nullable=False),
    # The source's own spelling (`Bengals`, `SEA/DEN`).
    Column("source_team", Text, nullable=False),
    # NULL where the source gives 0 (an unknown year).
    Column("year_signed", Integer),
    Column("years", Integer, nullable=False),
    Column("value", DOLLARS, nullable=False),
    Column("apy", DOLLARS, nullable=False),
    Column("guaranteed", DOLLARS, nullable=False),
    Column("is_active", Boolean, nullable=False),
    Column("contract_type", Text),
    Column("status", Text),
    Column("draft_year", Integer),
    Column("draft_overall", Integer),
    Column("as_of", DateTime(True), nullable=False),
    recorded_at(),
    Index("nfl_contracts_player_idx", "player_id"),
    Index("nfl_contracts_team_idx", "team", "year_signed"),
)

NFL_CONTRACT_YEARS: Final = Table(
    "nfl_contract_years",
    METADATA,
    Column("contract_id", Text, primary_key=True),
    Column("season", Integer, primary_key=True),
    Column("team", Text, nullable=False),
    Column("base_salary", DOLLARS),
    Column("prorated_bonus", DOLLARS),
    Column("roster_bonus", DOLLARS),
    Column("option_bonus", DOLLARS),
    Column("guaranteed_salary", DOLLARS),
    Column("cap_number", DOLLARS, nullable=False),
    # The cap number's share of that season's cap, as the source gives it; NULL past its projected caps.
    Column("cap_percent", Double(53)),
    Column("cash_paid", DOLLARS),
    # A season the contract voids before: a cap charge of prorated bonus, no cash paid.
    Column("is_void_year", Boolean, nullable=False),
    Column("as_of", DateTime(True), nullable=False),
    recorded_at(),
    ForeignKeyConstraint(
        ["contract_id"],
        [f"{RESEARCH_SCHEMA}.nfl_contracts.contract_id"],
        ondelete="CASCADE",
        name="nfl_contract_years_contract_fk",
    ),
    Index("nfl_contract_years_season_idx", "season", "team"),
)

NFL_CAP_LEAGUE: Final = Table(
    "nfl_cap_league",
    METADATA,
    Column("season", Integer, primary_key=True),
    Column("cap", LEAGUE_DOLLARS, nullable=False),
    # True when derived from the contract lines; `clubs` is how many clubs implied a cap that season.
    Column("derived", Boolean, nullable=False),
    Column("source", Text, nullable=False),
    Column("clubs", Integer, nullable=False),
    recorded_at("computed_at"),
)

NFL_ROOKIE_SCALE: Final = Table(
    "nfl_rookie_scale",
    METADATA,
    Column("draft_year", Integer, primary_key=True),
    Column("overall", Integer, primary_key=True),
    Column("four_year_total", DOLLARS, nullable=False),
    Column("year_one_cap", DOLLARS, nullable=False),
    Column("year_two_cap", DOLLARS, nullable=False),
    Column("year_three_cap", DOLLARS, nullable=False),
    Column("year_four_cap", DOLLARS, nullable=False),
    # True for a slot with no signed contract, interpolated between its neighbours.
    Column("fitted", Boolean, nullable=False),
    recorded_at("computed_at"),
)

NFL_DRAFT_OUTCOMES: Final = Table(
    "nfl_draft_outcomes",
    METADATA,
    Column("season", Integer, primary_key=True),
    Column("pick", Integer, primary_key=True),
    Column("round", Integer, nullable=False),
    Column("team", Text, nullable=False),
    Column("player_name", Text, nullable=False),
    Column("position", Text, nullable=False),
    Column("college", Text),
    Column("pfr_player_id", Text),
    Column("cfb_player_id", Text),
    Column("player_id", Text),
    Column("w_av", Integer),
    Column("car_av", Integer),
    Column("dr_av", Integer),
    Column("games", Integer),
    Column("seasons_started", Integer),
    Column("probowls", Integer),
    Column("allpro", Integer),
    Column("read_at", DateTime(True), nullable=False),
    recorded_at(),
    Index("nfl_draft_outcomes_player_idx", "player_id"),
)

NFL_COMBINE: Final = Table(
    "nfl_combine",
    METADATA,
    # `pfr:<id>`, else `cfb:<id>`, else `name:<season>:<name>:<school>`.
    Column("combine_id", Text, primary_key=True),
    Column("season", Integer, nullable=False),
    Column("pfr_id", Text),
    Column("cfb_id", Text),
    Column("player_name", Text, nullable=False),
    Column("position", Text, nullable=False),
    Column("school", Text),
    Column("draft_team", Text),
    Column("draft_overall", Integer),
    Column("ht_in", Integer),
    Column("wt", Integer),
    Column("forty", Double(53)),
    Column("bench", Integer),
    Column("vertical", Double(53)),
    Column("broad_jump", Integer),
    Column("cone", Double(53)),
    Column("shuttle", Double(53)),
    Column("as_of", DateTime(True), nullable=False),
    recorded_at(),
    Index("nfl_combine_season_idx", "season"),
)

NFL_TRADES: Final = Table(
    "nfl_trades",
    METADATA,
    Column("trade_id", Integer, primary_key=True),
    Column("gave", Text, primary_key=True),
    Column("received", Text, primary_key=True),
    # `player:<pfr_id>` or `pick:<season>:<round>:<number, or the giving club for a future pick>`.
    Column("asset_key", Text, primary_key=True),
    Column("season", Integer, nullable=False),
    Column("trade_date", Date, nullable=False),
    Column("asset_kind", Text, nullable=False),
    Column("pfr_id", Text),
    Column("player_name", Text),
    Column("pick_season", Integer),
    Column("pick_round", Integer),
    Column("pick_number", Integer),
    Column("conditional", Boolean, nullable=False),
    Column("as_of", DateTime(True), nullable=False),
    recorded_at(),
    one_of("asset_kind", TRADE_ASSET_KINDS, "nfl_trades_asset_kind_ck"),
    Index("nfl_trades_pick_idx", "pick_season", "pick_round"),
)

NFL_PICK_RULINGS: Final = Table(
    "nfl_pick_rulings",
    METADATA,
    Column("season", Integer, primary_key=True),
    Column("round", Integer, primary_key=True),
    Column("team", Text, primary_key=True),
    Column("kind", Text, primary_key=True),
    # A club's second compensatory pick in one round is seq 2.
    Column("seq", Integer, primary_key=True),
    Column("pick_number", Integer),
    Column("source_url", Text, nullable=False),
    recorded_at(),
    one_of("kind", PICK_RULING_KINDS, "nfl_pick_rulings_kind_ck"),
    CheckConstraint("length(btrim(source_url)) > 0", name="nfl_pick_rulings_source_ck"),
)

NFL_PICK_OWNERSHIP: Final = Table(
    "nfl_pick_ownership",
    METADATA,
    Column("pick_season", Integer, primary_key=True),
    Column("round", Integer, primary_key=True),
    Column("original_team", Text, primary_key=True),
    # 0 for a club's own pick; a compensatory pick's ruling seq otherwise.
    Column("comp_seq", Integer, primary_key=True),
    Column("owner_team", Text, nullable=False),
    Column("pick_number", Integer),
    Column("via_trade_ids", ARRAY(Text), nullable=False),
    Column("computed_at", DateTime(True), nullable=False),
)

PROSPECTS: Final = Table(
    "prospects",
    METADATA,
    # `cfbd:<collegeAthleteId>`, or `board:<draft_year>:<name>:<school>` for a board entry no CFBD player matched.
    Column("prospect_id", Text, primary_key=True),
    Column("name", Text, nullable=False),
    # The contracts' position list (`QB ... LS`); the source's own word in `source_position`.
    Column("position", Text, nullable=False),
    Column("source_position", Text, nullable=False),
    Column("school", Text),
    Column("class_year", Integer),
    Column("cfb_player_id", Text),
    Column("draft_year", Integer, nullable=False),
    Column("as_of", DateTime(True), nullable=False),
    recorded_at(),
    Index("prospects_draft_year_idx", "draft_year"),
)

PROSPECT_BOARD_RANKS: Final = Table(
    "prospect_board_ranks",
    METADATA,
    Column("source", Text, primary_key=True),
    Column("prospect_id", Text, primary_key=True),
    Column("read_on", Date, primary_key=True),
    Column("rank", Integer, nullable=False),
    Column("position_rank", Integer),
    Column("grade", Double(53)),
    recorded_at(),
    ForeignKeyConstraint(
        ["prospect_id"],
        [f"{RESEARCH_SCHEMA}.prospects.prospect_id"],
        ondelete="CASCADE",
        name="prospect_board_ranks_prospect_fk",
    ),
    CheckConstraint("rank >= 1", name="prospect_board_ranks_rank_ck"),
)
