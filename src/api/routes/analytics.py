"""Seasonality and anomaly detection endpoints."""

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db_session
from src.api.routes.curves import _validate_commodity
from src.api.schemas import AnomalyResponse, SeasonalityResponse

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get(
    "/seasonality/{commodity}",
    response_model=list[SeasonalityResponse],
    summary="Get seasonal comparison data",
)
async def get_seasonality(
    commodity: str,
    db: AsyncSession = Depends(get_db_session),
) -> list[SeasonalityResponse]:
    """Returns current prices compared to historical averages by calendar month.

    Includes deviation percentage and z-score to identify when current
    prices diverge from seasonal norms.
    """
    symbol = _validate_commodity(commodity)

    rows = await db.execute(
        text("""
            SELECT commodity_symbol, settlement_date, contract_month,
                   current_price, historical_avg_price, historical_std,
                   deviation_pct, z_score
            FROM analytics.curve_seasonality
            WHERE commodity_symbol = :symbol
            ORDER BY settlement_date DESC, contract_month
            LIMIT 1000
        """),
        {"symbol": symbol},
    )

    return [
        SeasonalityResponse(
            commodity_symbol=r[0],
            settlement_date=r[1],
            contract_month=r[2],
            current_price=Decimal(str(r[3])),
            historical_avg_price=Decimal(str(r[4])),
            historical_std=Decimal(str(r[5])) if r[5] is not None else None,
            deviation_pct=Decimal(str(r[6])) if r[6] is not None else None,
            z_score=Decimal(str(r[7])) if r[7] is not None else None,
        )
        for r in rows.fetchall()
    ]


@router.get(
    "/anomalies",
    response_model=list[AnomalyResponse],
    summary="Get anomaly flags",
)
async def get_anomalies(
    commodity: str | None = Query(None, description="Filter by commodity symbol"),
    limit: int = Query(50, ge=1, le=500, description="Max rows to return"),
    db: AsyncSession = Depends(get_db_session),
) -> list[AnomalyResponse]:
    """Returns settlement prices flagged as anomalies based on rolling z-scores.

    A price is flagged when it deviates more than 2 standard deviations from
    its 30-day rolling average.
    """
    conditions: list[str] = []
    params: dict[str, Any] = {"limit": limit}

    if commodity:
        symbol = _validate_commodity(commodity)
        conditions.append("commodity_symbol = :symbol")
        params["symbol"] = symbol

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    rows = await db.execute(
        text(f"""
            SELECT commodity_symbol, settlement_date, contract_month,
                   settlement_price, rolling_30d_avg, rolling_30d_std,
                   z_score, is_anomaly
            FROM analytics.anomaly_flags
            {where}
            ORDER BY settlement_date DESC, commodity_symbol, contract_month
            LIMIT :limit
        """),
        params,
    )

    return [
        AnomalyResponse(
            commodity_symbol=r[0],
            settlement_date=r[1],
            contract_month=r[2],
            settlement_price=Decimal(str(r[3])),
            rolling_30d_avg=Decimal(str(r[4])) if r[4] is not None else None,
            rolling_30d_std=Decimal(str(r[5])) if r[5] is not None else None,
            z_score=Decimal(str(r[6])) if r[6] is not None else None,
            is_anomaly=r[7],
        )
        for r in rows.fetchall()
    ]
