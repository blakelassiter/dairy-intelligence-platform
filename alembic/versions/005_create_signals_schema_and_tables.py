"""Create signals schema and portfolio_var table.

Revision ID: 005
Revises: 004
Create Date: 2026-02-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision: str = "005"
down_revision: str | None = "004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

uuid_default = sa.text("gen_random_uuid()")


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS signals")

    op.create_table(
        "portfolio_var",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=uuid_default),
        sa.Column("calculation_date", sa.Date, nullable=False),
        sa.Column("portfolio_value", sa.Numeric(16, 2), nullable=False),
        sa.Column("var_95_1d", sa.Numeric(16, 2), nullable=False),
        sa.Column("var_99_1d", sa.Numeric(16, 2), nullable=False),
        sa.Column("var_95_10d", sa.Numeric(16, 2), nullable=False),
        sa.Column("total_exposure", sa.Numeric(16, 2), nullable=False),
        sa.Column("worst_case_loss", sa.Numeric(16, 2), nullable=False),
        sa.Column("volatility_window_days", sa.Integer, nullable=False),
        sa.Column("positions", JSONB, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        schema="signals",
    )


def downgrade() -> None:
    op.drop_table("portfolio_var", schema="signals")
    op.execute("DROP SCHEMA IF EXISTS signals CASCADE")
