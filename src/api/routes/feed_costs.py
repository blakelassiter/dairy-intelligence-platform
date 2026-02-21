"""Feed cost analysis endpoints."""

from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db_session
from src.api.schemas import FeedCostIndexResponse, FeedCostResponse

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get(
    "/feed-costs",
    response_model=list[FeedCostResponse],
    summary="Get feed cost prices",
)
async def get_feed_costs(
    commodity: str | None = Query(None, description="Filter by commodity name"),
    start_date: date | None = Query(None, description="Start date filter"),
    end_date: date | None = Query(None, description="End date filter"),
    db: AsyncSession = Depends(get_db_session),
) -> list[FeedCostResponse]:
    """Returns feed cost prices for corn, soybeans and soybean meal.

    Prices are sourced from IMF global commodity data via FRED. Includes
    per-bushel and per-short-ton conversions and month-over-month changes.
    """
    conditions: list[str] = []
    params: dict[str, Any] = {}

    if commodity:
        conditions.append("commodity = :commodity")
        params["commodity"] = commodity
    if start_date:
        conditions.append("observation_date >= :start_date")
        params["start_date"] = start_date
    if end_date:
        conditions.append("observation_date <= :end_date")
        params["end_date"] = end_date

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    rows = await db.execute(
        text(f"""
            SELECT observation_date, commodity, price_per_metric_ton,
                   approx_price_per_bushel, approx_price_per_short_ton,
                   mom_change_pct
            FROM market.mkt_feed_costs
            {where}
            ORDER BY observation_date DESC, commodity
            LIMIT 1000
        """),
        params,
    )

    return [
        FeedCostResponse(
            observation_date=r[0],
            commodity=r[1],
            price_per_metric_ton=Decimal(str(r[2])),
            approx_price_per_bushel=Decimal(str(r[3])) if r[3] is not None else None,
            approx_price_per_short_ton=Decimal(str(r[4])) if r[4] is not None else None,
            mom_change_pct=Decimal(str(r[5])) if r[5] is not None else None,
        )
        for r in rows.fetchall()
    ]


@router.get(
    "/feed-costs/index",
    response_model=list[FeedCostIndexResponse],
    summary="Get composite feed cost index",
)
async def get_feed_cost_index(
    db: AsyncSession = Depends(get_db_session),
) -> list[FeedCostIndexResponse]:
    """Returns the composite feed cost index with cost regime classification.

    The index estimates monthly feed cost per dairy cow based on corn and
    soybean meal prices. The cost regime (elevated, normal, depressed) compares
    current costs against the trailing 12-month average.
    """
    rows = await db.execute(
        text("""
            SELECT observation_date, corn_per_bushel, meal_per_short_ton,
                   monthly_feed_cost_per_cow, prev_month_cost, prev_year_cost,
                   mom_change_pct, yoy_change_pct, trailing_12mo_avg, cost_regime
            FROM analytics.feed_cost_index
            ORDER BY observation_date DESC
            LIMIT 500
        """),
    )

    return [
        FeedCostIndexResponse(
            observation_date=r[0],
            corn_per_bushel=Decimal(str(r[1])),
            meal_per_short_ton=Decimal(str(r[2])),
            monthly_feed_cost_per_cow=Decimal(str(r[3])),
            prev_month_cost=Decimal(str(r[4])) if r[4] is not None else None,
            prev_year_cost=Decimal(str(r[5])) if r[5] is not None else None,
            mom_change_pct=Decimal(str(r[6])) if r[6] is not None else None,
            yoy_change_pct=Decimal(str(r[7])) if r[7] is not None else None,
            trailing_12mo_avg=Decimal(str(r[8])) if r[8] is not None else None,
            cost_regime=r[9],
        )
        for r in rows.fetchall()
    ]
