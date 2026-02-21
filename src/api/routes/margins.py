"""Crush margin and basis calculation endpoints."""

from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db_session
from src.api.routes.curves import _validate_commodity
from src.api.schemas import BasisResponse, CrushMarginResponse

router = APIRouter(prefix="/margins", tags=["margins"])


@router.get(
    "/crush",
    response_model=list[CrushMarginResponse],
    summary="Get crush margin data",
)
async def get_crush_margins(
    start_date: date | None = Query(None, description="Start date filter"),
    end_date: date | None = Query(None, description="End date filter"),
    contract_month: date | None = Query(None, description="Filter by contract month"),
    db: AsyncSession = Depends(get_db_session),
) -> list[CrushMarginResponse]:
    """Returns milk crush margin calculations over time.

    Crush margin = (cheese_price * 10.0 + whey_price * 5.8) - milk_price.
    """
    conditions: list[str] = []
    params: dict[str, Any] = {}

    if start_date:
        conditions.append("settlement_date >= :start_date")
        params["start_date"] = start_date
    if end_date:
        conditions.append("settlement_date <= :end_date")
        params["end_date"] = end_date
    if contract_month:
        conditions.append("contract_month = :contract_month")
        params["contract_month"] = contract_month

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    # When no specific contract_month is requested, return only the
    # front-month contract per settlement date (earliest contract_month
    # >= settlement_date) so the time series has one value per date.
    if contract_month:
        query = f"""
            SELECT settlement_date, contract_month, crush_margin,
                   milk_price_cwt, cheese_price_lb, whey_price_lb,
                   cheese_yield, whey_yield
            FROM analytics.crush_margins
            {where}
            ORDER BY settlement_date DESC, contract_month
            LIMIT 1000
        """
    else:
        # Add front-month filter to existing conditions
        front_conditions = list(conditions) + ["contract_month >= settlement_date"]
        front_where = "WHERE " + " AND ".join(front_conditions)
        query = f"""
            WITH ranked AS (
                SELECT settlement_date, contract_month, crush_margin,
                       milk_price_cwt, cheese_price_lb, whey_price_lb,
                       cheese_yield, whey_yield,
                       ROW_NUMBER() OVER (
                           PARTITION BY settlement_date
                           ORDER BY contract_month
                       ) AS rn
                FROM analytics.crush_margins
                {front_where}
            )
            SELECT settlement_date, contract_month, crush_margin,
                   milk_price_cwt, cheese_price_lb, whey_price_lb,
                   cheese_yield, whey_yield
            FROM ranked
            WHERE rn = 1
            ORDER BY settlement_date DESC
            LIMIT 1000
        """

    rows = await db.execute(text(query), params)

    return [
        CrushMarginResponse(
            settlement_date=r[0],
            contract_month=r[1],
            crush_margin=Decimal(str(r[2])),
            milk_price_cwt=Decimal(str(r[3])),
            cheese_price_lb=Decimal(str(r[4])),
            whey_price_lb=Decimal(str(r[5])),
            cheese_yield=Decimal(str(r[6])),
            whey_yield=Decimal(str(r[7])),
        )
        for r in rows.fetchall()
    ]


@router.get(
    "/basis/{commodity}",
    response_model=list[BasisResponse],
    summary="Get basis calculations",
)
async def get_basis(
    commodity: str,
    start_date: date | None = Query(None, description="Start date filter"),
    end_date: date | None = Query(None, description="End date filter"),
    db: AsyncSession = Depends(get_db_session),
) -> list[BasisResponse]:
    """Returns basis calculations (spot proxy - futures) with rolling statistics.

    Uses front-month futures as spot proxy since CME spot call data is not
    yet available in this POC.
    """
    symbol = _validate_commodity(commodity)

    conditions = ["commodity_symbol = :symbol"]
    params: dict[str, Any] = {"symbol": symbol}

    if start_date:
        conditions.append("settlement_date >= :start_date")
        params["start_date"] = start_date
    if end_date:
        conditions.append("settlement_date <= :end_date")
        params["end_date"] = end_date

    where = " AND ".join(conditions)

    rows = await db.execute(
        text(f"""
            SELECT commodity_symbol, settlement_date, front_month_contract,
                   spot_proxy_price, basis, basis_30d_avg, basis_30d_std
            FROM analytics.basis_calculations
            WHERE {where}
            ORDER BY settlement_date DESC
            LIMIT 500
        """),
        params,
    )

    return [
        BasisResponse(
            commodity_symbol=r[0],
            settlement_date=r[1],
            front_month_contract=r[2],
            spot_proxy_price=Decimal(str(r[3])),
            basis=Decimal(str(r[4])),
            basis_30d_avg=Decimal(str(r[5])) if r[5] is not None else None,
            basis_30d_std=Decimal(str(r[6])) if r[6] is not None else None,
        )
        for r in rows.fetchall()
    ]
