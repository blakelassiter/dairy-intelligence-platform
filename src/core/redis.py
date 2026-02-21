"""Redis client factory and connection management."""

import redis.asyncio as aioredis

from src.core.config import Settings


def create_redis_client(settings: Settings) -> aioredis.Redis:
    """Create an async Redis client from settings."""
    return aioredis.from_url(
        settings.redis_url,
        decode_responses=True,
    )
