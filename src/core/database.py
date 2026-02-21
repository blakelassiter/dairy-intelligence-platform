"""SQLAlchemy engine and session factory for PostgreSQL."""

from collections.abc import AsyncGenerator

from sqlalchemy import Engine, create_engine
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, sessionmaker

from src.core.config import Settings


def create_sync_engine(settings: Settings) -> Engine:
    """Create a synchronous SQLAlchemy engine. Used by Alembic and dbt."""
    return create_engine(
        settings.database_url_sync,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
    )


def create_async_db_engine(settings: Settings) -> AsyncEngine:
    """Create an async SQLAlchemy engine. Used by FastAPI and Dagster."""
    return create_async_engine(
        settings.database_url,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
    )


def create_sync_session_factory(settings: Settings) -> sessionmaker[Session]:
    """Create a synchronous session factory."""
    engine = create_sync_engine(settings)
    return sessionmaker(bind=engine, expire_on_commit=False)


def create_async_session_factory(settings: Settings) -> async_sessionmaker[AsyncSession]:
    """Create an async session factory."""
    engine = create_async_db_engine(settings)
    return async_sessionmaker(bind=engine, expire_on_commit=False)


async def get_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncSession, None]:
    """Yield an async session, ensuring cleanup on exit."""
    async with session_factory() as session:
        yield session
