"""Trade signal and dislocation scanner endpoints."""

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db_session
from src.api.schemas import DislocationResponse, TradeSignalResponse

router = APIRouter(prefix="/signals", tags=["signals"])


@router.get(
    "/trade",
    response_model=list[TradeSignalResponse],
    summary="Get latest trade signals",
)
async def get_trade_signals(
    commodity: str | None = Query(None, description="Filter by commodity symbol"),
    direction: str | None = Query(None, description="Filter by direction (BUY/WAIT/SELL)"),
    active_only: bool = Query(False, description="Only return non-expired signals"),
    db: AsyncSession = Depends(get_db_session),
) -> list[TradeSignalResponse]:
    """Returns rule-based BUY/WAIT/SELL trade signals for all commodities.

    By default returns recent signals regardless of expiry. Set active_only=true
    to filter to non-expired signals only.
    """
    conditions: list[str] = []
    params: dict[str, Any] = {}

    if active_only:
        conditions.append("expires_at > now()")
    if commodity:
        conditions.append("commodity_symbol = :commodity")
        params["commodity"] = commodity.upper()
    if direction:
        conditions.append("direction = :direction")
        params["direction"] = direction.upper()

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    rows = await db.execute(
        text(f"""
            SELECT signal_id, commodity_symbol, signal_date, direction,
                   confidence, rationale, expires_at::text,
                   curve_shape, seasonal_deviation_pct, crush_margin_trend,
                   front_month_price, back_month_price, market_driver_bias,
                   cot_bias
            FROM signals.trade_signals
            {where}
            ORDER BY signal_date DESC, confidence DESC
            LIMIT 100
        """),
        params,
    )

    return [
        TradeSignalResponse(
            signal_id=r[0],
            commodity_symbol=r[1],
            signal_date=r[2],
            direction=r[3],
            confidence=Decimal(str(r[4])),
            rationale=r[5],
            expires_at=r[6],
            curve_shape=r[7],
            seasonal_deviation_pct=Decimal(str(r[8])),
            crush_margin_trend=r[9],
            front_month_price=Decimal(str(r[10])),
            back_month_price=Decimal(str(r[11])),
            market_driver_bias=r[12],
            cot_bias=r[13],
        )
        for r in rows.fetchall()
    ]


@router.get(
    "/dislocations",
    response_model=list[DislocationResponse],
    summary="Get active market dislocations",
)
async def get_dislocations(
    min_z_score: float = Query(2.0, description="Minimum absolute z-score threshold"),
    commodity: str | None = Query(None, description="Filter by instrument symbol"),
    db: AsyncSession = Depends(get_db_session),
) -> list[DislocationResponse]:
    """Returns active dislocations where price spreads deviate significantly
    from historical norms.

    Only returns non-expired dislocations above the z-score threshold.
    """
    conditions = ["expires_at > now()", "abs(z_score) >= :min_z"]
    params: dict[str, Any] = {"min_z": min_z_score}

    if commodity:
        upper = commodity.upper()
        conditions.append("(instrument_a = :commodity OR instrument_b = :commodity)")
        params["commodity"] = upper

    where = " AND ".join(conditions)

    rows = await db.execute(
        text(f"""
            SELECT dislocation_id, detection_date, instrument_a, instrument_b,
                   spread_name, current_spread, historical_avg_spread,
                   historical_std, z_score, estimated_value_per_unit,
                   suggested_action, expires_at::text
            FROM signals.dislocations
            WHERE {where}
            ORDER BY abs(z_score) DESC, detection_date DESC
            LIMIT 200
        """),
        params,
    )

    return [
        DislocationResponse(
            dislocation_id=r[0],
            detection_date=r[1],
            instrument_a=r[2],
            instrument_b=r[3],
            spread_name=r[4],
            current_spread=Decimal(str(r[5])),
            historical_avg_spread=Decimal(str(r[6])),
            historical_std=Decimal(str(r[7])),
            z_score=Decimal(str(r[8])),
            estimated_value_per_unit=Decimal(str(r[9])),
            suggested_action=r[10],
            expires_at=r[11],
        )
        for r in rows.fetchall()
    ]
