"""The mock draft's on-field inputs, one row per player and season.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-09

Lane 312: `nfl_player_seasons`, the snaps per phase and the season stat sums the draft value model
reads, written by `research.draftsim.value.season_inputs`. Declared in
`research.db.schema.draftsim_inputs`.
"""

from collections.abc import Sequence
from typing import Final

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SCHEMA: Final = "research"


def upgrade() -> None:
    op.create_table(
        "nfl_player_seasons",
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("player_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("position", sa.Text(), nullable=False),
        sa.Column("team", sa.Text(), nullable=False),
        sa.Column("games", sa.Integer(), nullable=False),
        sa.Column("offense_snaps", sa.Integer(), nullable=False),
        sa.Column("defense_snaps", sa.Integer(), nullable=False),
        sa.Column("st_snaps", sa.Integer(), nullable=False),
        sa.Column("team_offense_snaps", sa.Integer(), nullable=False),
        sa.Column("team_defense_snaps", sa.Integer(), nullable=False),
        sa.Column("team_st_snaps", sa.Integer(), nullable=False),
        sa.Column("birth_date", sa.Date(), nullable=True),
        sa.Column("stats", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("games >= 0", name="nfl_player_seasons_games_ck"),
        sa.PrimaryKeyConstraint("season", "player_id"),
        schema=_SCHEMA,
        comment="current state per season: a re-read of a season replaces its rows",
    )


def downgrade() -> None:
    op.drop_table("nfl_player_seasons", schema=_SCHEMA)
