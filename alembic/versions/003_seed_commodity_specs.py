"""Seed commodity_specs with 7 dairy instruments.

Revision ID: 003
Revises: 002
Create Date: 2026-02-16
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "003"
down_revision: str | None = "002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# 7 CME dairy futures contracts per ADR-013 and data-sources.md
DAIRY_SPECS = [
    ("DC", "Class III Milk", "dairy", "CME", "200000.000000", "$/cwt", "0.010000", 24, "cash"),
    ("GDK", "Class IV Milk", "dairy", "CME", "200000.000000", "$/cwt", "0.010000", 24, "cash"),
    ("CSC", "Cash-Settled Cheese", "dairy", "CME", "20000.000000", "$/lb", "0.001000", 24, "cash"),
    ("BLK", "Block Cheese", "dairy", "CME", "20000.000000", "$/lb", "0.001000", 24, "cash"),
    ("CB", "Cash-Settled Butter", "dairy", "CME", "20000.000000", "$/lb", "0.002500", 24, "cash"),
    ("GNF", "Nonfat Dry Milk", "dairy", "CME", "44000.000000", "$/lb", "0.002500", 24, "cash"),
    ("DY", "Dry Whey", "dairy", "CME", "44000.000000", "$/lb", "0.002500", 24, "cash"),
]


def upgrade() -> None:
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

    for spec in DAIRY_SPECS:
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
    symbols = [s[0] for s in DAIRY_SPECS]
    placeholders = ", ".join(f"'{s}'" for s in symbols)
    op.execute(f"DELETE FROM commodity_specs WHERE symbol IN ({placeholders})")
