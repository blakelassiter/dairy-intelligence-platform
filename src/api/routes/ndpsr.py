"""NDPSR dairy spot price and basis endpoints."""

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db_session
from src.api.schemas import NDPSRBasisResponse, NDPSRSpotResponse

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get(
    "/ndpsr",
    response_model=list[NDPSRSpotResponse],
    summary="Get NDPSR dairy spot prices",
)
async def get_ndpsr_prices(
    commodity: str | None = Query(None, description="Filter by CME symbol"),
    limit: int = Query(500, ge=1, le=2000),
    db: AsyncSession = Depends(get_db_session),
) -> list[NDPSRSpotResponse]:
    """Returns NDPSR-reported dairy spot prices with rolling averages.

    These are the weighted average prices from the National Dairy
    Products Sales Report that CME dairy futures settle against.
    """
    conditions: list[str] = []
    params: dict[str, Any] = {"limit": limit}

    if commodity:
        conditions.append("cme_symbol = :commodity")
        params["commodity"] = commodity.upper()

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    rows = await db.execute(
        text(f"""
            SELECT cme_symbol, commodity_name, report_date,
                   price_per_lb, pop_change_pct,
                   rolling_4period_avg
            FROM market.mkt_ndpsr_prices
            {where}
            ORDER BY report_date DESC, cme_symbol
            LIMIT :limit
        """),
        params,
    )

    return [
        NDPSRSpotResponse(
            commodity_symbol=r[0],
            commodity_name=r[1],
            report_date=r[2],
            spot_price=Decimal(str(r[3])),
            pop_change_pct=(Decimal(str(r[4])) if r[4] is not None else None),
            rolling_4period_avg=(Decimal(str(r[5])) if r[5] is not None else None),
        )
        for r in rows.fetchall()
    ]


@router.get(
    "/ndpsr/basis",
    response_model=list[NDPSRBasisResponse],
    summary="Get spot-vs-futures basis from NDPSR data",
)
async def get_ndpsr_basis(
    commodity: str | None = Query(None, description="Filter by CME symbol"),
    limit: int = Query(500, ge=1, le=2000),
    db: AsyncSession = Depends(get_db_session),
) -> list[NDPSRBasisResponse]:
    """Returns the real spot-vs-futures basis using NDPSR spot prices
    and CME front-month futures settlements.

    Basis = NDPSR spot - CME front-month futures. Tracking this spread
    helps procurement managers understand slippage between hedge price
    and realized price.
    """
    conditions: list[str] = []
    params: dict[str, Any] = {"limit": limit}

    if commodity:
        conditions.append("commodity_symbol = :commodity")
        params["commodity"] = commodity.upper()

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    rows = await db.execute(
        text(f"""
            SELECT commodity_symbol, settlement_date,
                   spot_proxy_price, basis,
                   basis_30d_avg, basis_30d_std,
                   front_month_contract
            FROM analytics.basis_calculations
            {where}
            ORDER BY settlement_date DESC, commodity_symbol
            LIMIT :limit
        """),
        params,
    )

    return [
        NDPSRBasisResponse(
            commodity_symbol=r[0],
            report_date=r[1],
            ndpsr_spot=Decimal(str(r[2])),
            cme_futures=Decimal(str(r[2] - r[3])) if r[3] is not None else Decimal(str(r[2])),
            basis=(Decimal(str(r[3])) if r[3] is not None else Decimal("0")),
            rolling_basis_avg=(Decimal(str(r[4])) if r[4] is not None else None),
            rolling_basis_std=(Decimal(str(r[5])) if r[5] is not None else None),
        )
        for r in rows.fetchall()
    ]
