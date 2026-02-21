"""FastAPI dependency injection callables."""

from collections.abc import AsyncGenerator

from fastapi import Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import Settings


async def get_db_session(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session from the app-level session factory."""
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        yield session


async def get_redis(request: Request) -> Redis:
    """Return the app-level Redis client."""
    client: Redis = request.app.state.redis
    return client


def get_settings(request: Request) -> Settings:
    """Return the app-level Settings instance."""
    settings: Settings = request.app.state.settings
    return settings
