"""Commodity specification endpoints."""

from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db_session
from src.api.schemas import CommodityResponse

router = APIRouter(prefix="/commodities", tags=["commodities"])


@router.get("", response_model=list[CommodityResponse], summary="List all commodities")
async def list_commodities(
    db: AsyncSession = Depends(get_db_session),
) -> list[CommodityResponse]:
    """Returns all available commodity specifications from the reference table."""
    rows = await db.execute(
        text("""
        SELECT symbol, name, asset_class, exchange, contract_size,
               price_unit, tick_size, contract_months, settlement_type
        FROM public.commodity_specs
        ORDER BY symbol
    """)
    )

    return [
        CommodityResponse(
            symbol=r[0],
            name=r[1],
            asset_class=r[2],
            exchange=r[3],
            contract_size=Decimal(str(r[4])),
            price_unit=r[5],
            tick_size=Decimal(str(r[6])),
            contract_months=r[7],
            settlement_type=r[8],
        )
        for r in rows.fetchall()
    ]
