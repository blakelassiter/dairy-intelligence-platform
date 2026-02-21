"""Product pricing scenario endpoints."""

import hashlib
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_db_session
from src.api.schemas import PricingScenarioResponse
from src.models.pydantic.signals import PRODUCT_SPECS, PricingRequest

router = APIRouter(prefix="/pricing", tags=["pricing"])

VALID_PRODUCTS = {"cheddar_cheese", "butter", "nfdm", "dry_whey"}


@router.get(
    "/scenarios",
    response_model=list[PricingScenarioResponse],
    summary="Get latest pricing scenarios",
)
async def get_pricing_scenarios(
    product: str | None = Query(None, description="Filter by product name"),
    db: AsyncSession = Depends(get_db_session),
) -> list[PricingScenarioResponse]:
    """Returns cost-based pricing scenarios for the most recent calculation date.

    Each scenario includes cost breakdown, recommended selling price and
    market context for one of the four dairy products.
    """
    conditions = [
        "calculation_date = (SELECT MAX(calculation_date) FROM signals.pricing_scenarios)"
    ]
    params: dict[str, Any] = {}

    if product:
        if product not in VALID_PRODUCTS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid product. Must be one of: {', '.join(sorted(VALID_PRODUCTS))}",
            )
        conditions.append("product = :product")
        params["product"] = product

    where = " AND ".join(conditions)

    rows = await db.execute(
        text(f"""
            SELECT scenario_id, product, calculation_date, cost_basis_per_unit,
                   target_margin_pct, recommended_quote, quote_valid_days,
                   milk_cost_per_lb, processing_cost_per_lb, total_cost_per_lb,
                   current_spot_proxy, forward_3mo, cost_trend
            FROM signals.pricing_scenarios
            WHERE {where}
            ORDER BY product
        """),
        params,
    )

    return [
        PricingScenarioResponse(
            scenario_id=r[0],
            product=r[1],
            calculation_date=r[2],
            cost_basis_per_unit=Decimal(str(r[3])),
            target_margin_pct=Decimal(str(r[4])),
            recommended_quote=Decimal(str(r[5])),
            quote_valid_days=r[6],
            milk_cost_per_lb=Decimal(str(r[7])),
            processing_cost_per_lb=Decimal(str(r[8])),
            total_cost_per_lb=Decimal(str(r[9])),
            current_spot_proxy=Decimal(str(r[10])),
            forward_3mo=Decimal(str(r[11])) if r[11] is not None else None,
            cost_trend=r[12],
        )
        for r in rows.fetchall()
    ]


@router.post(
    "/calculate",
    response_model=PricingScenarioResponse,
    summary="Calculate custom pricing scenario",
)
async def calculate_pricing(
    request: PricingRequest,
    db: AsyncSession = Depends(get_db_session),
) -> PricingScenarioResponse:
    """Calculates a pricing scenario on the fly using latest market data.

    Useful for what-if analysis with custom margin targets and processing costs.
    """
    if request.product not in VALID_PRODUCTS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid product. Must be one of: {', '.join(sorted(VALID_PRODUCTS))}",
        )

    spec = PRODUCT_SPECS[request.product]
    instrument = spec["instrument"]
    yield_factor = spec["yield_factor"]

    # Get the latest front-month price for this product's source instrument
    front_row = await db.execute(
        text("""
            SELECT settlement_date, settlement_price, contract_month
            FROM market.mkt_daily_settlements
            WHERE commodity_symbol = :instrument
              AND contract_month >= settlement_date
              AND is_price_valid = true
            ORDER BY settlement_date DESC, contract_month ASC
            LIMIT 1
        """),
        {"instrument": instrument},
    )
    front = front_row.fetchone()
    if front is None:
        raise HTTPException(
            status_code=404,
            detail=f"No market data available for instrument {instrument}",
        )

    calc_date = front[0]
    milk_price_cwt = Decimal(str(front[1]))

    # Get 3-month forward price
    fwd_row = await db.execute(
        text("""
            SELECT settlement_price
            FROM market.mkt_daily_settlements
            WHERE commodity_symbol = :instrument
              AND settlement_date = :calc_date
              AND contract_month >= :calc_date + interval '3 months'
              AND is_price_valid = true
            ORDER BY contract_month ASC
            LIMIT 1
        """),
        {"instrument": instrument, "calc_date": calc_date},
    )
    fwd = fwd_row.fetchone()
    forward_3mo = Decimal(str(fwd[0])) if fwd else None

    # Get 10-day price history for trend detection
    hist_rows = await db.execute(
        text("""
            WITH front_prices AS (
                SELECT settlement_date, settlement_price,
                       ROW_NUMBER() OVER (
                           PARTITION BY settlement_date
                           ORDER BY contract_month ASC
                       ) AS rn
                FROM market.mkt_daily_settlements
                WHERE commodity_symbol = :instrument
                  AND contract_month >= settlement_date
                  AND is_price_valid = true
            )
            SELECT settlement_date, settlement_price
            FROM front_prices
            WHERE rn = 1
            ORDER BY settlement_date DESC
            LIMIT 11
        """),
        {"instrument": instrument},
    )
    history = hist_rows.fetchall()

    # Calculate cost trend from price history
    cost_trend = "stable"
    if len(history) >= 11:
        current_price = Decimal(str(history[0][1]))
        price_10d_ago = Decimal(str(history[10][1]))
        if price_10d_ago > 0:
            pct_change = (current_price - price_10d_ago) / price_10d_ago
            if pct_change > Decimal("0.01"):
                cost_trend = "rising"
            elif pct_change < Decimal("-0.01"):
                cost_trend = "falling"

    # Calculate quote validity from volatility
    quote_valid_days = 14
    if len(history) >= 2:
        daily_changes = []
        for i in range(len(history) - 1):
            price_curr = Decimal(str(history[i][1])) / yield_factor
            price_prev = Decimal(str(history[i + 1][1])) / yield_factor
            daily_changes.append(abs(price_curr - price_prev))

        avg_change = sum(daily_changes[:10]) / min(len(daily_changes), 10)
        total_cost = milk_price_cwt / yield_factor + request.processing_cost_per_lb

        if avg_change > 0:
            threshold = total_cost * Decimal("0.01")
            days = int(threshold / avg_change)
            quote_valid_days = max(1, min(14, days))

    # Compute costs and quote
    milk_cost_per_lb = milk_price_cwt / yield_factor
    total_cost_per_lb = milk_cost_per_lb + request.processing_cost_per_lb
    recommended_quote = total_cost_per_lb / (1 - request.target_margin_pct)

    scenario_id = hashlib.md5((request.product + str(calc_date)).encode()).hexdigest()

    return PricingScenarioResponse(
        scenario_id=scenario_id,
        product=request.product,
        calculation_date=calc_date,
        cost_basis_per_unit=total_cost_per_lb,
        target_margin_pct=request.target_margin_pct,
        recommended_quote=recommended_quote,
        quote_valid_days=quote_valid_days,
        milk_cost_per_lb=milk_cost_per_lb,
        processing_cost_per_lb=request.processing_cost_per_lb,
        total_cost_per_lb=total_cost_per_lb,
        current_spot_proxy=milk_price_cwt,
        forward_3mo=forward_3mo,
        cost_trend=cost_trend,
    )
