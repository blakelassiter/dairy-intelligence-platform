"""Dagster asset for warming the Redis cache with latest forward curves."""

import asyncio

import redis.asyncio as aioredis
import structlog
from dagster import AssetExecutionContext, Output, asset

from pipelines.resources import DatabaseResource, RedisResource
from src.cache.warming import warm_cache

logger = structlog.get_logger(__name__)


@asset(
    group_name="cache",
    deps=["forward_curves"],
    description="Warm Redis cache with latest forward curves",
)
def warm_curve_cache(
    context: AssetExecutionContext,
    database: DatabaseResource,
    redis: RedisResource,
) -> Output[None]:
    """Read latest curves from analytics.forward_curves and store in Redis."""
    session = database.get_session()
    redis_client = aioredis.from_url(redis.url, decode_responses=True)

    try:
        results = asyncio.get_event_loop().run_until_complete(warm_cache(redis_client, session))
    finally:
        asyncio.get_event_loop().run_until_complete(redis_client.aclose())
        session.close()

    total_points = sum(results.values())
    context.log.info(
        f"Cache warming complete: {len(results)} commodities, {total_points} total points"
    )
    for commodity, count in results.items():
        context.log.info(f"  {commodity}: {count} points")

    return Output(
        None,
        metadata={
            "commodities_cached": len(results),
            "total_points": total_points,
            "details": {k: v for k, v in results.items()},
        },
    )
