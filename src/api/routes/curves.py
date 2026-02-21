"""Forward curve endpoints - the primary latency target."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import JSONResponse

from src.api.dependencies import get_db_session, get_redis
from src.api.schemas import CurvePointResponse, ForwardCurveResponse
from src.cache.curves import get_latest_curve

router = APIRouter(prefix="/curves", tags=["curves"])

# Valid commodity symbols
_VALID_SYMBOLS = {"DC", "GDK", "CSC", "BLK", "CB", "GNF", "DY"}


def _validate_commodity(commodity: str) -> str:
    upper = commodity.upper()
    if upper not in _VALID_SYMBOLS:
        raise HTTPException(status_code=404, detail=f"Unknown commodity: {commodity}")
    return upper


@router.get(
    "/{commodity}",
    response_model=ForwardCurveResponse,
    summary="Get latest forward curve",
)
async def get_curve(
    commodity: str,
    method: str | None = Query(None, description="Filter by interpolation method"),
    redis: Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    """Returns the most recent forward curve for a commodity.

    Tries Redis cache first for sub-10ms latency. Falls back to database on
    cache miss. The X-Cache response header indicates HIT or MISS.
    """
    symbol = _validate_commodity(commodity)
    cache_status = "MISS"

    # Try cache first (skip when a specific method is requested because
    # the cache does not distinguish by interpolation method)
    cached = None
    if method is None:
        cached = await get_latest_curve(redis, symbol)
    if cached is not None:
        cache_status = "HIT"
        resp = ForwardCurveResponse(
            commodity_symbol=cached.commodity_symbol,
            as_of_date=cached.as_of_date,
            interpolation_method=cached.interpolation_method,
            points=[
                CurvePointResponse(
                    curve_date=p.curve_date,
                    interpolated_price=p.interpolated_price,
                    days_to_delivery=p.days_to_delivery,
                    is_knot_point=p.is_knot_point,
                )
                for p in cached.points
            ],
            knot_count=cached.knot_count,
            arbitrage_violations=cached.arbitrage_violations,
        )
        content = resp.model_dump(mode="json")
        response = JSONResponse(content=content)
        response.headers["X-Cache"] = cache_status
        return response

    # Database fallback
    method_filter = ""
    params: dict[str, Any] = {"symbol": symbol}
    if method:
        method_filter = "AND interpolation_method = :method"
        params["method"] = method

    row = await db.execute(
        text(f"""
            SELECT DISTINCT as_of_date
            FROM analytics.forward_curves
            WHERE commodity_symbol = :symbol {method_filter}
            ORDER BY as_of_date DESC
            LIMIT 1
        """),
        params,
    )
    latest_date = row.scalar()
    if latest_date is None:
        raise HTTPException(status_code=404, detail=f"No curve data for {symbol}")

    params["as_of"] = latest_date
    rows = await db.execute(
        text(f"""
            SELECT curve_date, interpolated_price, days_to_delivery,
                   is_knot_point, interpolation_method
            FROM analytics.forward_curves
            WHERE commodity_symbol = :symbol AND as_of_date = :as_of {method_filter}
            ORDER BY curve_date
        """),
        params,
    )
    results = rows.fetchall()

    points = [
        CurvePointResponse(
            curve_date=r[0],
            interpolated_price=Decimal(str(r[1])),
            days_to_delivery=r[2],
            is_knot_point=r[3],
        )
        for r in results
    ]
    interp_method = results[0][4] if results else "cubic_spline"
    knot_count = sum(1 for p in points if p.is_knot_point)

    resp = ForwardCurveResponse(
        commodity_symbol=symbol,
        as_of_date=latest_date,
        interpolation_method=interp_method,
        points=points,
        knot_count=knot_count,
        arbitrage_violations=0,
    )
    content = resp.model_dump(mode="json")
    response = JSONResponse(content=content)
    response.headers["X-Cache"] = cache_status
    return response


@router.get(
    "/{commodity}/history",
    response_model=list[ForwardCurveResponse],
    summary="Get historical forward curves",
)
async def get_curve_history(
    commodity: str,
    dates: str | None = Query(None, description="Comma-separated ISO dates"),
    days_back: int = Query(30, description="Look back N days for snapshot dates"),
    db: AsyncSession = Depends(get_db_session),
) -> list[ForwardCurveResponse]:
    """Returns curves for multiple dates for historical comparison.

    Either provide specific dates or use days_back to get snapshots at
    today, today-30d and today-90d.
    """
    symbol = _validate_commodity(commodity)

    if dates:
        target_dates = [date.fromisoformat(d.strip()) for d in dates.split(",")]
    else:
        # Get the most recent date from the data
        row = await db.execute(
            text("""
                SELECT MAX(as_of_date) FROM analytics.forward_curves
                WHERE commodity_symbol = :symbol
            """),
            {"symbol": symbol},
        )
        max_date = row.scalar()
        if max_date is None:
            return []
        target_dates = [
            max_date,
            max_date - timedelta(days=days_back),
            max_date - timedelta(days=days_back * 3),
        ]

    curves: list[ForwardCurveResponse] = []

    for target in target_dates:
        # Find the closest available date at or before the target
        row = await db.execute(
            text("""
                SELECT DISTINCT as_of_date
                FROM analytics.forward_curves
                WHERE commodity_symbol = :symbol AND as_of_date <= :target
                ORDER BY as_of_date DESC LIMIT 1
            """),
            {"symbol": symbol, "target": target},
        )
        actual_date = row.scalar()
        if actual_date is None:
            continue

        rows = await db.execute(
            text("""
                SELECT curve_date, interpolated_price, days_to_delivery,
                       is_knot_point, interpolation_method
                FROM analytics.forward_curves
                WHERE commodity_symbol = :symbol AND as_of_date = :as_of
                ORDER BY curve_date
            """),
            {"symbol": symbol, "as_of": actual_date},
        )
        results = rows.fetchall()
        if not results:
            continue

        points = [
            CurvePointResponse(
                curve_date=r[0],
                interpolated_price=Decimal(str(r[1])),
                days_to_delivery=r[2],
                is_knot_point=r[3],
            )
            for r in results
        ]
        interp_method = results[0][4]
        knot_count = sum(1 for p in points if p.is_knot_point)

        curves.append(
            ForwardCurveResponse(
                commodity_symbol=symbol,
                as_of_date=actual_date,
                interpolation_method=interp_method,
                points=points,
                knot_count=knot_count,
                arbitrage_violations=0,
            )
        )

    return curves
