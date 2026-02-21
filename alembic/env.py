"""Alembic migration environment configuration.

Reads DATABASE_URL_SYNC from environment (not hardcoded).
"""

import os
from logging.config import fileConfig

from sqlalchemy import create_engine, pool

from alembic import context
from src.models.sqlalchemy.base import Base
from src.models.sqlalchemy.reference import CommoditySpecRow  # noqa: F401

# Import all models so Alembic sees them for autogenerate
from src.models.sqlalchemy.staging import (  # noqa: F401
    RawCMESettlement,
    RawEIAEnergy,
    RawFREDRates,
    RawUSDAColdStorage,
    RawUSDADairy,
    RawUSDANdpsr,
)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_url() -> str:
    """Get database URL from environment. Never hardcoded."""
    url = os.environ.get("DATABASE_URL_SYNC")
    if url:
        return url
    # Fallback: build from components
    host = os.environ.get("DB_HOST", "localhost")
    port = os.environ.get("DB_PORT", "5432")
    user = os.environ.get("DB_USER", "dairy_intel")
    password = os.environ.get("DB_PASSWORD", "dairy_intel")
    dbname = os.environ.get("DB_NAME", "dairy_intel")
    return f"postgresql://{user}:{password}@{host}:{port}/{dbname}"


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode - generates SQL script."""
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode - connects to database."""
    connectable = create_engine(get_url(), poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
