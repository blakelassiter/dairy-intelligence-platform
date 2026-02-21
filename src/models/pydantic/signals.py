"""Pydantic models for decision intelligence signals and risk metrics."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class TradeSignal(BaseModel):
    """Rule-based trade signal for a commodity on a given date."""

    model_config = ConfigDict(strict=True)

    signal_id: str = Field(..., description="Deterministic hash of commodity + date")
    commodity_symbol: str = Field(..., description="CME product symbol")
    signal_date: date = Field(..., description="Date the signal was generated")
    direction: str = Field(..., description="BUY, SELL or WAIT")
    confidence: Decimal = Field(..., ge=0, le=1, description="Signal confidence 0.00 - 1.00")
    rationale: str = Field(..., description="Human-readable explanation of the signal")
    expires_at: datetime = Field(..., description="Signal validity window end")

    curve_shape: str = Field(..., description="contango, backwardation or flat")
    seasonal_deviation_pct: Decimal = Field(
        ..., description="Current price deviation from 5-year seasonal average"
    )
    crush_margin_trend: str = Field(..., description="expanding, compressing or stable")
    front_month_price: Decimal = Field(..., description="Front-month settlement price")
    back_month_price: Decimal = Field(..., description="12-month deferred price")


class Dislocation(BaseModel):
    """Abnormal spread between related instruments."""

    model_config = ConfigDict(strict=True)

    dislocation_id: str = Field(..., description="Deterministic hash of inputs")
    detection_date: date = Field(..., description="Date the dislocation was detected")
    instrument_a: str = Field(..., description="First instrument symbol")
    instrument_b: str = Field(..., description="Second instrument symbol")
    spread_name: str = Field(..., description="Human-readable spread name")
    current_spread: Decimal = Field(..., description="Current spread value")
    historical_avg_spread: Decimal = Field(..., description="60-day rolling average spread")
    historical_std: Decimal = Field(..., description="60-day rolling standard deviation")
    z_score: Decimal = Field(..., description="Standard deviations from mean")
    estimated_value_per_unit: Decimal = Field(
        ..., description="Dollar value of acting on the dislocation"
    )
    suggested_action: str = Field(..., description="Recommended response")
    expires_at: datetime = Field(..., description="Dislocation validity window end")


class PortfolioPosition(BaseModel):
    """A single position in the reference portfolio."""

    model_config = ConfigDict(strict=True)

    commodity_symbol: str = Field(..., description="CME product symbol")
    position_type: str = Field(..., description="long or short")
    contracts: int = Field(..., description="Number of contracts")
    contract_size: Decimal = Field(..., description="Size per contract from commodity_specs")
    entry_price: Decimal = Field(..., description="Entry price per unit")


class VaRResult(BaseModel):
    """Portfolio Value-at-Risk calculation result."""

    model_config = ConfigDict(strict=True)

    calculation_date: date = Field(..., description="Date of the VaR calculation")
    portfolio_value: Decimal = Field(..., description="Total notional portfolio value")
    var_95_1d: Decimal = Field(..., description="1-day 95% VaR")
    var_99_1d: Decimal = Field(..., description="1-day 99% VaR")
    var_95_10d: Decimal = Field(..., description="10-day 95% VaR (regulatory)")
    total_exposure: Decimal = Field(..., description="Gross notional unhedged exposure")
    positions: list[PortfolioPosition] = Field(..., description="Portfolio position breakdown")
    worst_case_loss: Decimal = Field(..., description="Historical worst day applied to portfolio")
    volatility_window_days: int = Field(..., description="Return lookback period in days")


DAIRY_PRODUCTS = Literal["cheddar_cheese", "butter", "nfdm", "dry_whey"]

# Product definitions: source instrument, yield factor (lbs product per cwt milk)
PRODUCT_SPECS: dict[str, dict[str, Any]] = {
    "cheddar_cheese": {"instrument": "DC", "yield_factor": Decimal("10.0")},
    "butter": {"instrument": "GDK", "yield_factor": Decimal("4.39")},
    "nfdm": {"instrument": "GDK", "yield_factor": Decimal("8.07")},
    "dry_whey": {"instrument": "DC", "yield_factor": Decimal("5.8")},
}


class PricingScenario(BaseModel):
    """Cost-based pricing scenario for a dairy product."""

    model_config = ConfigDict(strict=True)

    scenario_id: str = Field(..., description="Deterministic hash of product + date")
    product: DAIRY_PRODUCTS = Field(..., description="Dairy product name")
    calculation_date: date = Field(..., description="Date of the pricing calculation")
    cost_basis_per_unit: Decimal = Field(..., description="Total cost per lb of product")
    target_margin_pct: Decimal = Field(
        ..., ge=0, le=1, description="Target profit margin as decimal"
    )
    recommended_quote: Decimal = Field(..., description="Minimum selling price per lb")
    quote_valid_days: int = Field(
        ..., ge=1, le=14, description="Days before curve movement invalidates the quote"
    )

    milk_cost_per_lb: Decimal = Field(..., description="Raw material cost per lb of product")
    processing_cost_per_lb: Decimal = Field(..., description="Processing cost per lb")
    total_cost_per_lb: Decimal = Field(..., description="Milk cost + processing cost per lb")

    current_spot_proxy: Decimal = Field(
        ..., description="Front-month futures price for this product"
    )
    forward_3mo: Decimal | None = Field(None, description="3-month forward price if available")
    cost_trend: str = Field(..., description="Cost direction: rising, falling or stable")


class PricingRequest(BaseModel):
    """Input parameters for pricing calculation."""

    product: DAIRY_PRODUCTS = Field(..., description="Which dairy product to price")
    target_margin_pct: Decimal = Field(
        default=Decimal("0.15"), ge=0, lt=1, description="Target margin as decimal"
    )
    processing_cost_per_lb: Decimal = Field(
        default=Decimal("0.25"), gt=0, description="Processing cost per lb"
    )
    volume_lbs: int = Field(default=40000, gt=0, description="Volume in lbs")
