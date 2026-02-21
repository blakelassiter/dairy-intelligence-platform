"""Settlement price endpoints."""

from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db_session
from src.api.routes.curves import _validate_commodity
from src.api.schemas import SettlementResponse

router = APIRouter(prefix="/settlements", tags=["settlements"])


@router.get(
    "/{commodity}",
    response_model=list[SettlementResponse],
    summary="Get settlement data",
)
async def get_settlements(
    commodity: str,
    start_date: date | None = Query(None, description="Start date filter (inclusive)"),
    end_date: date | None = Query(None, description="End date filter (inclusive)"),
    contract_month: date | None = Query(None, description="Filter by specific contract month"),
    limit: int = Query(100, ge=1, le=1000, description="Max rows to return"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
    db: AsyncSession = Depends(get_db_session),
) -> list[SettlementResponse]:
    """Returns raw settlement prices from the market layer with optional filters."""
    symbol = _validate_commodity(commodity)

    conditions = ["commodity_symbol = :symbol", "is_price_valid = true"]
    params: dict[str, Any] = {"symbol": symbol, "limit": limit, "offset": offset}

    if start_date:
        conditions.append("settlement_date >= :start_date")
        params["start_date"] = start_date
    if end_date:
        conditions.append("settlement_date <= :end_date")
        params["end_date"] = end_date
    if contract_month:
        conditions.append("contract_month = :contract_month")
        params["contract_month"] = contract_month

    where = " AND ".join(conditions)

    rows = await db.execute(
        text(f"""
            SELECT commodity_symbol, contract_month, settlement_date,
                   settlement_price, volume, open_interest
            FROM market.mkt_daily_settlements
            WHERE {where}
            ORDER BY settlement_date DESC, contract_month
            LIMIT :limit OFFSET :offset
        """),
        params,
    )

    return [
        SettlementResponse(
            commodity_symbol=r[0],
            contract_month=r[1],
            settlement_date=r[2],
            price=Decimal(str(r[3])),
            volume=r[4],
            open_interest=r[5],
        )
        for r in rows.fetchall()
    ]
