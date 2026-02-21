"""Add EIA energy staging table and energy commodity specs.

Revision ID: 004
Revises: 003
Create Date: 2026-02-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision: str = "004"
down_revision: str | None = "003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

uuid_default = sa.text("gen_random_uuid()")

# Energy commodity specs: WTI Crude Oil and Henry Hub Natural Gas
ENERGY_SPECS = [
    ("CL", "WTI Crude Oil", "energy", "NYMEX", "1000.000000", "$/bbl", "0.010000", 12, "physical"),
    (
        "NG",
        "Henry Hub Natural Gas",
        "energy",
        "NYMEX",
        "10000.000000",
        "$/MMBtu",
        "0.001000",
        12,
        "physical",
    ),
]


def upgrade() -> None:
    # staging.raw_eia_energy
    op.create_table(
        "raw_eia_energy",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=uuid_default),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("source", sa.String(50), nullable=False, server_default="eia"),
        sa.Column("raw_data", JSONB, nullable=False),
        schema="staging",
    )

    op.create_index(
        "ix_raw_eia_energy_ingested_at",
        "raw_eia_energy",
        ["ingested_at"],
        schema="staging",
    )

    # Insert energy commodity specs
    commodity_specs = sa.table(
        "commodity_specs",
        sa.column("symbol", sa.String),
        sa.column("name", sa.String),
        sa.column("asset_class", sa.String),
        sa.column("exchange", sa.String),
        sa.column("contract_size", sa.Numeric),
        sa.column("price_unit", sa.String),
        sa.column("tick_size", sa.Numeric),
        sa.column("contract_months", sa.Integer),
        sa.column("settlement_type", sa.String),
    )

    for spec in ENERGY_SPECS:
        op.execute(
            commodity_specs.insert().values(
                symbol=spec[0],
                name=spec[1],
                asset_class=spec[2],
                exchange=spec[3],
                contract_size=spec[4],
                price_unit=spec[5],
                tick_size=spec[6],
                contract_months=spec[7],
                settlement_type=spec[8],
            )
        )


def downgrade() -> None:
    symbols = [s[0] for s in ENERGY_SPECS]
    placeholders = ", ".join(f"'{s}'" for s in symbols)
    op.execute(f"DELETE FROM commodity_specs WHERE symbol IN ({placeholders})")

    op.drop_index(
        "ix_raw_eia_energy_ingested_at",
        table_name="raw_eia_energy",
        schema="staging",
    )
    op.drop_table("raw_eia_energy", schema="staging")
