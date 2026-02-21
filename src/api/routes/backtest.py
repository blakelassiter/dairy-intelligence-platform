"""Signal model backtest endpoints."""

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db_session
from src.api.schemas import BacktestDetailResponse, BacktestSummaryResponse

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get(
    "/backtest",
    response_model=list[BacktestSummaryResponse],
    summary="Signal model comparison summary",
)
async def get_backtest_summary(
    commodity: str | None = Query(None, description="Filter by commodity (or ALL for overall)"),
    db: AsyncSession = Depends(get_db_session),
) -> list[BacktestSummaryResponse]:
    """Returns aggregated backtest metrics for 3-condition, 4-condition
    and 5-condition signal model variants. Includes per-commodity and
    overall summaries with hit rates at 1d, 5d and 20d horizons."""
    conditions: list[str] = []
    params: dict[str, Any] = {}

    if commodity:
        conditions.append("commodity_symbol = :commodity")
        params["commodity"] = commodity.upper()

    where = "WHERE " + " AND ".join(conditions) if conditions else ""

    rows = await db.execute(
        text(f"""
            SELECT model_variant, commodity_symbol, total_signals,
                   buy_count, sell_count, avg_confidence,
                   hit_rate_1d, hit_rate_5d, hit_rate_20d,
                   avg_return_on_hit, avg_return_on_miss, sharpe_analog,
                   improvement_vs_base_1d, improvement_vs_base_5d,
                   improvement_vs_base_20d
            FROM signals.signal_model_summary
            {where}
            ORDER BY commodity_symbol, model_variant
        """),
        params,
    )

    return [
        BacktestSummaryResponse(
            model_variant=r[0],
            commodity_symbol=r[1],
            total_signals=r[2],
            buy_count=r[3],
            sell_count=r[4],
            avg_confidence=Decimal(str(r[5])),
            hit_rate_1d=Decimal(str(r[6])) if r[6] is not None else None,
            hit_rate_5d=Decimal(str(r[7])) if r[7] is not None else None,
            hit_rate_20d=Decimal(str(r[8])) if r[8] is not None else None,
            avg_return_on_hit=Decimal(str(r[9])) if r[9] is not None else None,
            avg_return_on_miss=Decimal(str(r[10])) if r[10] is not None else None,
            sharpe_analog=Decimal(str(r[11])) if r[11] is not None else None,
            improvement_vs_base_1d=Decimal(str(r[12])) if r[12] is not None else None,
            improvement_vs_base_5d=Decimal(str(r[13])) if r[13] is not None else None,
            improvement_vs_base_20d=Decimal(str(r[14])) if r[14] is not None else None,
        )
        for r in rows.fetchall()
    ]


@router.get(
    "/backtest/{commodity}",
    response_model=list[BacktestDetailResponse],
    summary="Detailed backtest signals for a commodity",
)
async def get_backtest_detail(
    commodity: str,
    model_variant: str | None = Query(None, description="Filter by model variant"),
    limit: int = Query(1000, ge=1, le=5000),
    db: AsyncSession = Depends(get_db_session),
) -> list[BacktestDetailResponse]:
    """Returns signal-level backtest results for a specific commodity
    with all three model variants and hit/miss outcomes at each horizon."""
    conditions = ["commodity_symbol = :commodity"]
    params: dict[str, Any] = {"commodity": commodity.upper(), "limit": limit}

    if model_variant:
        conditions.append("model_variant = :variant")
        params["variant"] = model_variant

    where = " AND ".join(conditions)

    rows = await db.execute(
        text(f"""
            SELECT signal_date, commodity_symbol, model_variant,
                   signal_direction, confidence_score, price_at_signal,
                   next_1d_return, next_5d_return, next_20d_return,
                   hit_1d, hit_5d, hit_20d,
                   curve_shape, seasonal_deviation_pct, crush_margin_trend,
                   market_driver_bias, cot_bias
            FROM signals.signal_backtest
            WHERE {where}
            ORDER BY signal_date DESC, model_variant
            LIMIT :limit
        """),
        params,
    )

    return [
        BacktestDetailResponse(
            signal_date=r[0],
            commodity_symbol=r[1],
            model_variant=r[2],
            signal_direction=r[3],
            confidence_score=Decimal(str(r[4])),
            price_at_signal=Decimal(str(r[5])),
            next_1d_return=Decimal(str(r[6])) if r[6] is not None else None,
            next_5d_return=Decimal(str(r[7])) if r[7] is not None else None,
            next_20d_return=Decimal(str(r[8])) if r[8] is not None else None,
            hit_1d=r[9],
            hit_5d=r[10],
            hit_20d=r[11],
            curve_shape=r[12],
            seasonal_deviation_pct=Decimal(str(r[13])),
            crush_margin_trend=r[14],
            market_driver_bias=r[15],
            cot_bias=r[16],
        )
        for r in rows.fetchall()
    ]
