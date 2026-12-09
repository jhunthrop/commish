"""The NFL mock draft's data foundation.

Revision ID: 0028
Revises: 0026
Create Date: 2026-12-09

Lane 311 (mock draft phase 1): `nfl_contracts` and `nfl_contract_years`, `nfl_cap_league`,
`nfl_rookie_scale`, `nfl_draft_outcomes`, `nfl_combine`, `nfl_trades`, `nfl_pick_rulings`,
`nfl_pick_ownership`, `prospects` and `prospect_board_ranks`. Declared in `research.db.schema.draftsim`.
`nfl_pick_rulings` is seeded with no rows: no 2027 forfeiture or compensatory ruling was citable on
2026-12-09 (compensatory picks are announced in March).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "nfl_cap_league",
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("cap", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("derived", sa.Boolean(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("clubs", sa.Integer(), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("season"),
        schema="research",
    )
    op.create_table(
        "nfl_combine",
        sa.Column("combine_id", sa.Text(), nullable=False),
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("pfr_id", sa.Text(), nullable=True),
        sa.Column("cfb_id", sa.Text(), nullable=True),
        sa.Column("player_name", sa.Text(), nullable=False),
        sa.Column("position", sa.Text(), nullable=False),
        sa.Column("school", sa.Text(), nullable=True),
        sa.Column("draft_team", sa.Text(), nullable=True),
        sa.Column("draft_overall", sa.Integer(), nullable=True),
        sa.Column("ht_in", sa.Integer(), nullable=True),
        sa.Column("wt", sa.Integer(), nullable=True),
        sa.Column("forty", sa.Double(precision=53), nullable=True),
        sa.Column("bench", sa.Integer(), nullable=True),
        sa.Column("vertical", sa.Double(precision=53), nullable=True),
        sa.Column("broad_jump", sa.Integer(), nullable=True),
        sa.Column("cone", sa.Double(precision=53), nullable=True),
        sa.Column("shuttle", sa.Double(precision=53), nullable=True),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("combine_id"),
        schema="research",
    )
    op.create_index("nfl_combine_season_idx", "nfl_combine", ["season"], unique=False, schema="research")
    op.create_table(
        "nfl_contracts",
        sa.Column("contract_id", sa.Text(), nullable=False),
        sa.Column("player_id", sa.Text(), nullable=True),
        sa.Column("otc_id", sa.Integer(), nullable=False),
        sa.Column("player_name", sa.Text(), nullable=False),
        sa.Column("position", sa.Text(), nullable=False),
        sa.Column("team", sa.Text(), nullable=False),
        sa.Column("source_team", sa.Text(), nullable=False),
        sa.Column("year_signed", sa.Integer(), nullable=True),
        sa.Column("years", sa.Integer(), nullable=False),
        sa.Column("value", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("apy", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("guaranteed", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("contract_type", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("draft_year", sa.Integer(), nullable=True),
        sa.Column("draft_overall", sa.Integer(), nullable=True),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("contract_id"),
        schema="research",
    )
    op.create_index("nfl_contracts_player_idx", "nfl_contracts", ["player_id"], unique=False, schema="research")
    op.create_index("nfl_contracts_team_idx", "nfl_contracts", ["team", "year_signed"], unique=False, schema="research")
    op.create_table(
        "nfl_draft_outcomes",
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("pick", sa.Integer(), nullable=False),
        sa.Column("round", sa.Integer(), nullable=False),
        sa.Column("team", sa.Text(), nullable=False),
        sa.Column("player_name", sa.Text(), nullable=False),
        sa.Column("position", sa.Text(), nullable=False),
        sa.Column("college", sa.Text(), nullable=True),
        sa.Column("pfr_player_id", sa.Text(), nullable=True),
        sa.Column("cfb_player_id", sa.Text(), nullable=True),
        sa.Column("player_id", sa.Text(), nullable=True),
        sa.Column("w_av", sa.Integer(), nullable=True),
        sa.Column("car_av", sa.Integer(), nullable=True),
        sa.Column("dr_av", sa.Integer(), nullable=True),
        sa.Column("games", sa.Integer(), nullable=True),
        sa.Column("seasons_started", sa.Integer(), nullable=True),
        sa.Column("probowls", sa.Integer(), nullable=True),
        sa.Column("allpro", sa.Integer(), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("season", "pick"),
        schema="research",
    )
    op.create_index(
        "nfl_draft_outcomes_player_idx", "nfl_draft_outcomes", ["player_id"], unique=False, schema="research"
    )
    op.create_table(
        "nfl_pick_ownership",
        sa.Column("pick_season", sa.Integer(), nullable=False),
        sa.Column("round", sa.Integer(), nullable=False),
        sa.Column("original_team", sa.Text(), nullable=False),
        sa.Column("comp_seq", sa.Integer(), nullable=False),
        sa.Column("owner_team", sa.Text(), nullable=False),
        sa.Column("pick_number", sa.Integer(), nullable=True),
        sa.Column("via_trade_ids", sa.ARRAY(sa.Text()), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("pick_season", "round", "original_team", "comp_seq"),
        schema="research",
    )
    op.create_table(
        "nfl_pick_rulings",
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("round", sa.Integer(), nullable=False),
        sa.Column("team", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("pick_number", sa.Integer(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("kind IN ('forfeited', 'compensatory')", name="nfl_pick_rulings_kind_ck"),
        sa.CheckConstraint("length(btrim(source_url)) > 0", name="nfl_pick_rulings_source_ck"),
        sa.PrimaryKeyConstraint("season", "round", "team", "kind", "seq"),
        schema="research",
    )
    op.create_table(
        "nfl_rookie_scale",
        sa.Column("draft_year", sa.Integer(), nullable=False),
        sa.Column("overall", sa.Integer(), nullable=False),
        sa.Column("four_year_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("year_one_cap", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("year_two_cap", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("year_three_cap", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("year_four_cap", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("fitted", sa.Boolean(), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("draft_year", "overall"),
        schema="research",
    )
    op.create_table(
        "nfl_trades",
        sa.Column("trade_id", sa.Integer(), nullable=False),
        sa.Column("gave", sa.Text(), nullable=False),
        sa.Column("received", sa.Text(), nullable=False),
        sa.Column("asset_key", sa.Text(), nullable=False),
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("asset_kind", sa.Text(), nullable=False),
        sa.Column("pfr_id", sa.Text(), nullable=True),
        sa.Column("player_name", sa.Text(), nullable=True),
        sa.Column("pick_season", sa.Integer(), nullable=True),
        sa.Column("pick_round", sa.Integer(), nullable=True),
        sa.Column("pick_number", sa.Integer(), nullable=True),
        sa.Column("conditional", sa.Boolean(), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("asset_kind IN ('player', 'pick')", name="nfl_trades_asset_kind_ck"),
        sa.PrimaryKeyConstraint("trade_id", "gave", "received", "asset_key"),
        schema="research",
    )
    op.create_index("nfl_trades_pick_idx", "nfl_trades", ["pick_season", "pick_round"], unique=False, schema="research")
    op.create_table(
        "prospects",
        sa.Column("prospect_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("position", sa.Text(), nullable=False),
        sa.Column("source_position", sa.Text(), nullable=False),
        sa.Column("school", sa.Text(), nullable=True),
        sa.Column("class_year", sa.Integer(), nullable=True),
        sa.Column("cfb_player_id", sa.Text(), nullable=True),
        sa.Column("draft_year", sa.Integer(), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("prospect_id"),
        schema="research",
    )
    op.create_index("prospects_draft_year_idx", "prospects", ["draft_year"], unique=False, schema="research")
    op.create_table(
        "nfl_contract_years",
        sa.Column("contract_id", sa.Text(), nullable=False),
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("team", sa.Text(), nullable=False),
        sa.Column("base_salary", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("prorated_bonus", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("roster_bonus", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("option_bonus", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("guaranteed_salary", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("cap_number", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("cap_percent", sa.Double(precision=53), nullable=True),
        sa.Column("cash_paid", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("is_void_year", sa.Boolean(), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["contract_id"],
            ["research.nfl_contracts.contract_id"],
            name="nfl_contract_years_contract_fk",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("contract_id", "season"),
        schema="research",
    )
    op.create_index(
        "nfl_contract_years_season_idx", "nfl_contract_years", ["season", "team"], unique=False, schema="research"
    )
    op.create_table(
        "prospect_board_ranks",
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("prospect_id", sa.Text(), nullable=False),
        sa.Column("read_on", sa.Date(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("position_rank", sa.Integer(), nullable=True),
        sa.Column("grade", sa.Double(precision=53), nullable=True),
        sa.Column("ingested_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("rank >= 1", name="prospect_board_ranks_rank_ck"),
        sa.ForeignKeyConstraint(
            ["prospect_id"],
            ["research.prospects.prospect_id"],
            name="prospect_board_ranks_prospect_fk",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("source", "prospect_id", "read_on"),
        schema="research",
    )


def downgrade() -> None:
    op.drop_table("prospect_board_ranks", schema="research")
    op.drop_index("nfl_contract_years_season_idx", table_name="nfl_contract_years", schema="research")
    op.drop_table("nfl_contract_years", schema="research")
    op.drop_index("prospects_draft_year_idx", table_name="prospects", schema="research")
    op.drop_table("prospects", schema="research")
    op.drop_index("nfl_trades_pick_idx", table_name="nfl_trades", schema="research")
    op.drop_table("nfl_trades", schema="research")
    op.drop_table("nfl_rookie_scale", schema="research")
    op.drop_table("nfl_pick_rulings", schema="research")
    op.drop_table("nfl_pick_ownership", schema="research")
    op.drop_index("nfl_draft_outcomes_player_idx", table_name="nfl_draft_outcomes", schema="research")
    op.drop_table("nfl_draft_outcomes", schema="research")
    op.drop_index("nfl_contracts_team_idx", table_name="nfl_contracts", schema="research")
    op.drop_index("nfl_contracts_player_idx", table_name="nfl_contracts", schema="research")
    op.drop_table("nfl_contracts", schema="research")
    op.drop_index("nfl_combine_season_idx", table_name="nfl_combine", schema="research")
    op.drop_table("nfl_combine", schema="research")
    op.drop_table("nfl_cap_league", schema="research")
