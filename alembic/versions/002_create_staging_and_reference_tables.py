"""Create staging tables and reference tables.

Revision ID: 002
Revises: 001
Create Date: 2026-02-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision: str = "002"
down_revision: str | None = "001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

uuid_default = sa.text("gen_random_uuid()")


def upgrade() -> None:
    # staging.raw_cme_settlements
    op.create_table(
        "raw_cme_settlements",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=uuid_default),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("source", sa.String(50), nullable=False, server_default="cme_datamine"),
        sa.Column("raw_data", JSONB, nullable=False),
        schema="staging",
    )

    # staging.raw_usda_dairy
    op.create_table(
        "raw_usda_dairy",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=uuid_default),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("source", sa.String(50), nullable=False, server_default="usda_nass"),
        sa.Column("raw_data", JSONB, nullable=False),
        schema="staging",
    )

    # staging.raw_fred_rates
    op.create_table(
        "raw_fred_rates",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=uuid_default),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("source", sa.String(50), nullable=False, server_default="fred"),
        sa.Column("raw_data", JSONB, nullable=False),
        schema="staging",
    )

    # Indexes on ingested_at for time-range queries
    op.create_index(
        "ix_raw_cme_settlements_ingested_at",
        "raw_cme_settlements",
        ["ingested_at"],
        schema="staging",
    )
    op.create_index(
        "ix_raw_usda_dairy_ingested_at",
        "raw_usda_dairy",
        ["ingested_at"],
        schema="staging",
    )
    op.create_index(
        "ix_raw_fred_rates_ingested_at",
        "raw_fred_rates",
        ["ingested_at"],
        schema="staging",
    )

    # public.commodity_specs reference table
    op.create_table(
        "commodity_specs",
        sa.Column("symbol", sa.String(10), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("asset_class", sa.String(50), nullable=False),
        sa.Column("exchange", sa.String(20), nullable=False),
        sa.Column("contract_size", sa.Numeric(12, 6), nullable=False),
        sa.Column("price_unit", sa.String(20), nullable=False),
        sa.Column("tick_size", sa.Numeric(12, 6), nullable=False),
        sa.Column("contract_months", sa.Integer, nullable=False),
        sa.Column("settlement_type", sa.String(20), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("commodity_specs")
    op.drop_index(
        "ix_raw_fred_rates_ingested_at",
        table_name="raw_fred_rates",
        schema="staging",
    )
    op.drop_index(
        "ix_raw_usda_dairy_ingested_at",
        table_name="raw_usda_dairy",
        schema="staging",
    )
    op.drop_index(
        "ix_raw_cme_settlements_ingested_at",
        table_name="raw_cme_settlements",
        schema="staging",
    )
    op.drop_table("raw_fred_rates", schema="staging")
    op.drop_table("raw_usda_dairy", schema="staging")
    op.drop_table("raw_cme_settlements", schema="staging")
