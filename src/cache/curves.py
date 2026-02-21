"""Redis sorted set operations for forward curve caching.

Key pattern: curve:{commodity_symbol}:{as_of_date}
Latest pointer: curve:{commodity_symbol}:latest -> stores the as_of_date string
Score = epoch timestamp of curve_date (int)
Member = JSON-serialized CurvePoint
TTL = 24 hours
"""

import json
from datetime import UTC, date, datetime
from decimal import Decimal

from redis.asyncio import Redis

from src.models.pydantic.curves import CurvePoint, ForwardCurve

# Cache TTL: 24 hours in seconds
CACHE_TTL = 86400


def _cache_key(commodity: str, as_of_date: date) -> str:
    return f"curve:{commodity}:{as_of_date.isoformat()}"


def _latest_key(commodity: str) -> str:
    return f"curve:{commodity}:latest"


def _date_to_epoch(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp())


def _serialize_point(point: CurvePoint) -> str:
    return json.dumps(
        {
            "curve_date": point.curve_date.isoformat(),
            "interpolated_price": str(point.interpolated_price),
            "days_to_delivery": point.days_to_delivery,
            "is_knot_point": point.is_knot_point,
        }
    )


def _deserialize_point(raw: str) -> CurvePoint:
    data = json.loads(raw)
    return CurvePoint(
        curve_date=date.fromisoformat(data["curve_date"]),
        interpolated_price=Decimal(data["interpolated_price"]),
        days_to_delivery=data["days_to_delivery"],
        is_knot_point=data["is_knot_point"],
    )


async def store_curve(redis: Redis, curve: ForwardCurve) -> None:
    """Store a complete forward curve as a Redis sorted set.

    Uses pipeline for atomic update (delete old + add all new in one round-trip).
    Sets TTL of 24 hours. Updates the :latest pointer.
    """
    key = _cache_key(curve.commodity_symbol, curve.as_of_date)
    latest = _latest_key(curve.commodity_symbol)

    async with redis.pipeline(transaction=True) as pipe:
        pipe.delete(key)
        for point in curve.points:
            score = _date_to_epoch(point.curve_date)
            member = _serialize_point(point)
            pipe.zadd(key, {member: score})
        pipe.expire(key, CACHE_TTL)
        pipe.set(latest, curve.as_of_date.isoformat(), ex=CACHE_TTL)
        await pipe.execute()


async def get_curve(redis: Redis, commodity: str, as_of_date: date) -> ForwardCurve | None:
    """Retrieve a forward curve from cache. Returns None on cache miss."""
    key = _cache_key(commodity, as_of_date)
    members = await redis.zrange(key, 0, -1)

    if not members:
        return None

    points = [_deserialize_point(m) for m in members]
    knot_count = sum(1 for p in points if p.is_knot_point)

    return ForwardCurve(
        commodity_symbol=commodity,
        as_of_date=as_of_date,
        interpolation_method="cached",
        points=points,
        knot_count=knot_count,
        arbitrage_violations=0,
    )


async def get_latest_curve(redis: Redis, commodity: str) -> ForwardCurve | None:
    """Get the most recent curve for a commodity via the :latest pointer."""
    latest = _latest_key(commodity)
    as_of_str = await redis.get(latest)

    if not as_of_str:
        return None

    as_of_date = date.fromisoformat(as_of_str)
    return await get_curve(redis, commodity, as_of_date)


async def invalidate_curve(redis: Redis, commodity: str, as_of_date: date) -> None:
    """Delete a cached curve."""
    key = _cache_key(commodity, as_of_date)
    await redis.delete(key)
