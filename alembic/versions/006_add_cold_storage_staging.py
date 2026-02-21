"""Add USDA cold storage staging table.

Revision ID: 006
Revises: 005
Create Date: 2026-02-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision: str = "006"
down_revision: str | None = "005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

uuid_default = sa.text("gen_random_uuid()")


def upgrade() -> None:
    op.create_table(
        "raw_usda_cold_storage",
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

    op.create_index(
        "ix_raw_usda_cold_storage_ingested_at",
        "raw_usda_cold_storage",
        ["ingested_at"],
        schema="staging",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_raw_usda_cold_storage_ingested_at",
        table_name="raw_usda_cold_storage",
        schema="staging",
    )
    op.drop_table("raw_usda_cold_storage", schema="staging")
