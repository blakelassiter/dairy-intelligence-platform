"""Cross-market correlation and market driver endpoints."""

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db_session
from src.api.schemas import CorrelationResponse, MarketDriverResponse

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get(
    "/market-drivers",
    response_model=list[MarketDriverResponse],
    summary="Get market driver intelligence",
)
async def get_market_drivers(
    db: AsyncSession = Depends(get_db_session),
) -> list[MarketDriverResponse]:
    """Returns directional bias and intelligence summaries derived from
    cross-market correlations and current indicator values.

    Results are ordered by absolute correlation strength.
    """
    rows = await db.execute(
        text("""
            SELECT driver, affected_instrument, lead_months, correlation,
                   sample_size, indicator_trend_pct, directional_bias,
                   intelligence_summary
            FROM analytics.market_drivers
            ORDER BY abs(correlation) DESC
        """),
    )

    return [
        MarketDriverResponse(
            driver=r[0],
            affected_instrument=r[1],
            lead_months=r[2],
            correlation=Decimal(str(r[3])),
            sample_size=r[4],
            indicator_trend_pct=Decimal(str(r[5])),
            directional_bias=r[6],
            intelligence_summary=r[7],
        )
        for r in rows.fetchall()
    ]


@router.get(
    "/correlations",
    response_model=list[CorrelationResponse],
    summary="Get cross-market correlations",
)
async def get_correlations(
    relationship: str | None = Query(None, description="Filter by relationship name"),
    db: AsyncSession = Depends(get_db_session),
) -> list[CorrelationResponse]:
    """Returns Pearson correlations at lag offsets 0-4 months between
    market indicators and dairy futures prices.

    Optionally filter by a specific relationship.
    """
    conditions: list[str] = []
    params: dict[str, Any] = {}

    if relationship:
        conditions.append("relationship = :relationship")
        params["relationship"] = relationship

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    rows = await db.execute(
        text(f"""
            SELECT relationship, lag_offset, correlation, sample_size,
                   is_optimal_lag
            FROM analytics.cross_market_correlations
            {where}
            ORDER BY relationship, lag_offset
        """),
        params,
    )

    return [
        CorrelationResponse(
            relationship=r[0],
            lag_offset=r[1],
            correlation=Decimal(str(r[2])),
            sample_size=r[3],
            is_optimal_lag=r[4],
        )
        for r in rows.fetchall()
    ]
