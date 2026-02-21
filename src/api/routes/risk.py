"""Portfolio risk and Value-at-Risk endpoints."""

import json
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db_session
from src.api.schemas import (
    PortfolioPositionResponse,
    VaRHistoryResponse,
    VaRResponse,
)

router = APIRouter(prefix="/risk", tags=["risk"])


@router.get(
    "/var",
    response_model=VaRResponse,
    summary="Get latest portfolio VaR",
)
async def get_var(
    db: AsyncSession = Depends(get_db_session),
) -> VaRResponse:
    """Returns the most recent Value-at-Risk calculation with full position breakdown."""
    row = await db.execute(
        text("""
            SELECT calculation_date, portfolio_value, var_95_1d, var_99_1d,
                   var_95_10d, total_exposure, worst_case_loss,
                   volatility_window_days, positions
            FROM signals.portfolio_var
            ORDER BY calculation_date DESC, created_at DESC
            LIMIT 1
        """)
    )
    result = row.fetchone()
    if result is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="No VaR calculation available")

    positions_data = result[8]
    if isinstance(positions_data, str):
        positions_data = json.loads(positions_data)

    positions = [
        PortfolioPositionResponse(
            commodity_symbol=p["commodity_symbol"],
            position_type=p["position_type"],
            contracts=p["contracts"],
            contract_size=Decimal(str(p["contract_size"])),
            entry_price=Decimal(str(p["entry_price"])),
        )
        for p in positions_data
    ]

    return VaRResponse(
        calculation_date=result[0],
        portfolio_value=Decimal(str(result[1])),
        var_95_1d=Decimal(str(result[2])),
        var_99_1d=Decimal(str(result[3])),
        var_95_10d=Decimal(str(result[4])),
        total_exposure=Decimal(str(result[5])),
        positions=positions,
        worst_case_loss=Decimal(str(result[6])),
        volatility_window_days=result[7],
    )


@router.get(
    "/var/history",
    response_model=list[VaRHistoryResponse],
    summary="Get VaR history over time",
)
async def get_var_history(
    days_back: int = Query(30, ge=1, le=365, description="Number of days to look back"),
    db: AsyncSession = Depends(get_db_session),
) -> list[VaRHistoryResponse]:
    """Returns daily VaR calculations showing the risk trajectory over time."""
    rows = await db.execute(
        text("""
            SELECT calculation_date, portfolio_value, var_95_1d, var_99_1d,
                   var_95_10d, total_exposure
            FROM signals.portfolio_var
            WHERE calculation_date >= CURRENT_DATE - :days_back * INTERVAL '1 day'
            ORDER BY calculation_date DESC
        """),
        {"days_back": days_back},
    )

    return [
        VaRHistoryResponse(
            calculation_date=r[0],
            portfolio_value=Decimal(str(r[1])),
            var_95_1d=Decimal(str(r[2])),
            var_99_1d=Decimal(str(r[3])),
            var_95_10d=Decimal(str(r[4])),
            total_exposure=Decimal(str(r[5])),
        )
        for r in rows.fetchall()
    ]
