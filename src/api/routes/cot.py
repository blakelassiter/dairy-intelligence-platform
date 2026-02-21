"""CFTC Commitments of Traders positioning endpoints."""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db_session
from src.api.schemas import COTPositioningResponse, COTSummaryResponse

router = APIRouter(prefix="/analytics", tags=["analytics"])

_VALID_SYMBOLS = {"DC", "CSC", "CB", "GDK", "GNF"}


@router.get(
    "/cot",
    response_model=list[COTSummaryResponse],
    summary="Get current COT positioning for all dairy instruments",
)
async def get_cot_summary(
    db: AsyncSession = Depends(get_db_session),
) -> list[COTSummaryResponse]:
    """Returns current CFTC COT positioning analysis for all dairy
    instruments with contrarian signal detection.

    Each instrument shows managed money and commercial positioning,
    historical percentiles, extreme flags and intelligence summaries.
    """
    rows = await db.execute(
        text("""
            SELECT cme_symbol, commodity, report_date,
                   managed_money_net, managed_money_net_pctile,
                   managed_money_extreme_long, managed_money_extreme_short,
                   producer_merchant_net, producer_merchant_net_pctile,
                   producer_merchant_extreme_long, producer_merchant_extreme_short,
                   contrarian_signal, directional_bias, intelligence_summary
            FROM analytics.cot_analysis
            ORDER BY cme_symbol
        """),
    )

    return [
        COTSummaryResponse(
            cme_symbol=r[0],
            commodity=r[1],
            report_date=r[2],
            managed_money_net=r[3],
            managed_money_net_pctile=Decimal(str(r[4])),
            managed_money_extreme_long=r[5],
            managed_money_extreme_short=r[6],
            producer_merchant_net=r[7],
            producer_merchant_net_pctile=Decimal(str(r[8])),
            producer_merchant_extreme_long=r[9],
            producer_merchant_extreme_short=r[10],
            contrarian_signal=r[11],
            directional_bias=r[12],
            intelligence_summary=r[13],
        )
        for r in rows.fetchall()
    ]


@router.get(
    "/cot/{commodity}",
    response_model=list[COTPositioningResponse],
    summary="Get historical COT positioning for a commodity",
)
async def get_cot_history(
    commodity: str,
    limit: int = Query(104, ge=1, le=520, description="Max rows to return"),
    db: AsyncSession = Depends(get_db_session),
) -> list[COTPositioningResponse]:
    """Returns historical CFTC COT positioning for a specific commodity
    with net positions, percentiles and extreme flags.

    Default limit of 104 weeks (2 years of weekly data).
    """
    symbol = commodity.upper()
    if symbol not in _VALID_SYMBOLS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid commodity: {commodity}. Valid symbols: {sorted(_VALID_SYMBOLS)}",
        )

    rows = await db.execute(
        text("""
            SELECT p.report_date, p.commodity, p.cme_symbol, p.open_interest,
                   p.managed_money_net, p.managed_money_net_pctile,
                   p.managed_money_net_change,
                   p.managed_money_extreme_long, p.managed_money_extreme_short,
                   p.producer_merchant_net, p.producer_merchant_net_pctile,
                   p.producer_merchant_net_change,
                   p.producer_merchant_extreme_long, p.producer_merchant_extreme_short,
                   p.swap_dealer_net, p.other_reportable_net,
                   a.contrarian_signal, a.directional_bias, a.intelligence_summary
            FROM market.mkt_cot_positioning p
            LEFT JOIN analytics.cot_analysis a
                ON p.cme_symbol = a.cme_symbol
                AND p.report_date = a.report_date
            WHERE p.cme_symbol = :symbol
            ORDER BY p.report_date DESC
            LIMIT :limit
        """),
        {"symbol": symbol, "limit": limit},
    )

    return [
        COTPositioningResponse(
            report_date=r[0],
            commodity=r[1],
            cme_symbol=r[2],
            open_interest=r[3],
            managed_money_net=r[4],
            managed_money_net_pctile=Decimal(str(r[5])),
            managed_money_net_change=r[6],
            managed_money_extreme_long=r[7],
            managed_money_extreme_short=r[8],
            producer_merchant_net=r[9],
            producer_merchant_net_pctile=Decimal(str(r[10])),
            producer_merchant_net_change=r[11],
            producer_merchant_extreme_long=r[12],
            producer_merchant_extreme_short=r[13],
            swap_dealer_net=r[14],
            other_reportable_net=r[15],
            contrarian_signal=r[16],
            directional_bias=r[17],
            intelligence_summary=r[18],
        )
        for r in rows.fetchall()
    ]
