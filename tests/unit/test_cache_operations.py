"""Tests for Redis cache operations.

These tests require a running Redis instance. They are skipped if Redis
is not available.
"""

from datetime import date
from decimal import Decimal

import pytest

from src.cache.curves import get_curve, get_latest_curve, invalidate_curve, store_curve
from src.models.pydantic.curves import CurvePoint, ForwardCurve


def _redis_available() -> bool:
    """Check if Redis is running on localhost:6379."""
    try:
        import redis

        r = redis.Redis(host="localhost", port=6379, db=1)
        r.ping()
        r.close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _redis_available(), reason="Redis not running")


def _make_test_curve() -> ForwardCurve:
    """Create a simple test forward curve."""
    points = [
        CurvePoint(
            curve_date=date(2025, 11, 1),
            interpolated_price=Decimal("18.500000"),
            days_to_delivery=17,
            is_knot_point=True,
        ),
        CurvePoint(
            curve_date=date(2025, 11, 2),
            interpolated_price=Decimal("18.520000"),
            days_to_delivery=18,
            is_knot_point=False,
        ),
        CurvePoint(
            curve_date=date(2025, 11, 3),
            interpolated_price=Decimal("18.540000"),
            days_to_delivery=19,
            is_knot_point=False,
        ),
        CurvePoint(
            curve_date=date(2025, 12, 1),
            interpolated_price=Decimal("19.000000"),
            days_to_delivery=47,
            is_knot_point=True,
        ),
    ]
    return ForwardCurve(
        commodity_symbol="DC",
        as_of_date=date(2025, 10, 15),
        interpolation_method="cubic_spline",
        points=points,
        knot_count=2,
        arbitrage_violations=0,
    )


@pytest.fixture
async def redis_client():
    """Create a Redis client using test database (db=1)."""
    import redis.asyncio as aioredis

    client = aioredis.from_url("redis://localhost:6379/1", decode_responses=True)
    await client.flushdb()
    yield client
    await client.flushdb()
    await client.aclose()


@pytest.mark.asyncio
async def test_store_and_retrieve_curve(redis_client) -> None:
    """Store a curve, retrieve it, verify all fields match."""
    curve = _make_test_curve()
    await store_curve(redis_client, curve)

    retrieved = await get_curve(redis_client, "DC", date(2025, 10, 15))

    assert retrieved is not None
    assert retrieved.commodity_symbol == "DC"
    assert retrieved.as_of_date == date(2025, 10, 15)
    assert len(retrieved.points) == len(curve.points)

    for original, cached in zip(curve.points, retrieved.points, strict=True):
        assert original.curve_date == cached.curve_date
        assert original.interpolated_price == cached.interpolated_price
        assert original.days_to_delivery == cached.days_to_delivery
        assert original.is_knot_point == cached.is_knot_point


@pytest.mark.asyncio
async def test_get_nonexistent_curve_returns_none(redis_client) -> None:
    """Cache miss returns None, not an error."""
    result = await get_curve(redis_client, "NONEXISTENT", date(2025, 1, 1))
    assert result is None


@pytest.mark.asyncio
async def test_latest_pointer_updated(redis_client) -> None:
    """Storing a curve updates the :latest pointer."""
    curve = _make_test_curve()
    await store_curve(redis_client, curve)

    latest = await get_latest_curve(redis_client, "DC")
    assert latest is not None
    assert latest.as_of_date == date(2025, 10, 15)


@pytest.mark.asyncio
async def test_curve_precision_preserved(redis_client) -> None:
    """Decimal precision survives JSON serialization through Redis."""
    curve = _make_test_curve()
    await store_curve(redis_client, curve)

    retrieved = await get_curve(redis_client, "DC", date(2025, 10, 15))
    assert retrieved is not None

    for original, cached in zip(curve.points, retrieved.points, strict=True):
        assert original.interpolated_price == cached.interpolated_price
        # Verify 6 decimal places
        price_str = str(cached.interpolated_price)
        if "." in price_str:
            decimal_places = len(price_str.split(".")[1])
            assert decimal_places == 6


@pytest.mark.asyncio
async def test_invalidate_curve(redis_client) -> None:
    """Invalidating a curve removes it from cache."""
    curve = _make_test_curve()
    await store_curve(redis_client, curve)

    await invalidate_curve(redis_client, "DC", date(2025, 10, 15))

    result = await get_curve(redis_client, "DC", date(2025, 10, 15))
    assert result is None


@pytest.mark.asyncio
async def test_overwrite_curve(redis_client) -> None:
    """Storing a curve for the same key replaces the old one atomically."""
    curve1 = _make_test_curve()
    await store_curve(redis_client, curve1)

    # Create a different curve for the same key
    points = [
        CurvePoint(
            curve_date=date(2025, 11, 1),
            interpolated_price=Decimal("20.000000"),
            days_to_delivery=17,
            is_knot_point=True,
        ),
    ]
    curve2 = ForwardCurve(
        commodity_symbol="DC",
        as_of_date=date(2025, 10, 15),
        interpolation_method="pchip",
        points=points,
        knot_count=1,
        arbitrage_violations=0,
    )
    await store_curve(redis_client, curve2)

    retrieved = await get_curve(redis_client, "DC", date(2025, 10, 15))
    assert retrieved is not None
    assert len(retrieved.points) == 1
    assert retrieved.points[0].interpolated_price == Decimal("20.000000")
