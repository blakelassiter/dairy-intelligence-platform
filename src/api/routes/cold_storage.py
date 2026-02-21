"""Cold storage inventory analysis endpoints."""

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db_session
from src.api.schemas import ColdStorageResponse

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get(
    "/cold-storage",
    response_model=list[ColdStorageResponse],
    summary="Get cold storage inventory analysis",
)
async def get_cold_storage(
    commodity: str | None = Query(None, description="Filter by commodity name"),
    limit: int = Query(500, ge=1, le=2000, description="Max rows to return"),
    db: AsyncSession = Depends(get_db_session),
) -> list[ColdStorageResponse]:
    """Returns cold storage inventory levels with trend analysis.

    Includes month-over-month and year-over-year changes, seasonal deviation
    and trend classification (building, drawing, stable). Inventory direction
    is a leading indicator for dairy prices.
    """
    conditions: list[str] = []
    params: dict[str, Any] = {"limit": limit}

    if commodity:
        conditions.append("commodity_desc = :commodity")
        params["commodity"] = commodity

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    rows = await db.execute(
        text(f"""
            SELECT commodity_desc, report_date, stocks_lbs,
                   mom_change_lbs, mom_change_pct,
                   yoy_change_lbs, yoy_change_pct,
                   vs_seasonal_avg_pct, trend
            FROM analytics.cold_storage_analysis
            {where}
            ORDER BY report_date DESC, commodity_desc
            LIMIT :limit
        """),
        params,
    )

    return [
        ColdStorageResponse(
            commodity_desc=r[0],
            report_date=r[1],
            stocks_lbs=int(r[2]),
            mom_change_lbs=int(r[3]) if r[3] is not None else None,
            mom_change_pct=Decimal(str(r[4])) if r[4] is not None else None,
            yoy_change_lbs=int(r[5]) if r[5] is not None else None,
            yoy_change_pct=Decimal(str(r[6])) if r[6] is not None else None,
            vs_seasonal_avg_pct=Decimal(str(r[7])) if r[7] is not None else None,
            trend=r[8],
        )
        for r in rows.fetchall()
    ]
