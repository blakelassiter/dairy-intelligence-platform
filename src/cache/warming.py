"""Cache warming: load latest forward curves from the database into Redis."""

from decimal import Decimal

import structlog
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.cache.curves import store_curve
from src.models.pydantic.curves import CurvePoint, ForwardCurve

logger = structlog.get_logger(__name__)


async def warm_cache(
    redis: Redis,
    db_session: Session,
    commodities: list[str] | None = None,
) -> dict[str, int]:
    """Read latest curves from analytics.forward_curves, store in Redis.

    Returns dict of {commodity: point_count} for logging.
    """
    results: dict[str, int] = {}

    # Get the most recent as_of_date per commodity
    if commodities:
        placeholders = ", ".join(f"'{c}'" for c in commodities)
        where_clause = f"WHERE commodity_symbol IN ({placeholders})"
    else:
        where_clause = ""

    latest_dates = db_session.execute(
        text(f"""
        SELECT commodity_symbol, MAX(as_of_date) as latest_date
        FROM analytics.forward_curves
        {where_clause}
        GROUP BY commodity_symbol
    """)
    ).fetchall()

    for commodity_symbol, latest_date in latest_dates:
        rows = db_session.execute(
            text("""
                SELECT
                    curve_date,
                    interpolated_price,
                    days_to_delivery,
                    is_knot_point,
                    interpolation_method
                FROM analytics.forward_curves
                WHERE commodity_symbol = :symbol
                  AND as_of_date = :as_of_date
                ORDER BY curve_date
            """),
            {"symbol": commodity_symbol, "as_of_date": latest_date},
        ).fetchall()

        if not rows:
            continue

        points = [
            CurvePoint(
                curve_date=row[0],
                interpolated_price=Decimal(str(row[1])),
                days_to_delivery=row[2],
                is_knot_point=row[3],
            )
            for row in rows
        ]

        method = rows[0][4] if rows else "cubic_spline"
        knot_count = sum(1 for p in points if p.is_knot_point)

        curve = ForwardCurve(
            commodity_symbol=commodity_symbol,
            as_of_date=latest_date,
            interpolation_method=method,
            points=points,
            knot_count=knot_count,
            arbitrage_violations=0,
        )

        await store_curve(redis, curve)
        results[commodity_symbol] = len(points)
        logger.info(
            "cache_warmed",
            commodity=commodity_symbol,
            as_of_date=str(latest_date),
            points=len(points),
        )

    return results
