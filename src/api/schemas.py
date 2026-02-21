"""API response models with JSON-safe serialization.

Decimal fields are serialized as strings in JSON output since JSON has no
native decimal type. These models mirror the domain Pydantic models but
relax strict mode for API serialization.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, field_serializer


def _serialize_decimal(v: Decimal) -> str:
    return f"{v:.6f}"


def _serialize_decimal_optional(v: Decimal | None) -> str | None:
    if v is None:
        return None
    return f"{v:.6f}"


class CurvePointResponse(BaseModel):
    curve_date: date
    interpolated_price: Decimal
    days_to_delivery: int
    is_knot_point: bool

    @field_serializer("interpolated_price")
    @classmethod
    def ser_price(cls, v: Decimal) -> str:
        return _serialize_decimal(v)


class ForwardCurveResponse(BaseModel):
    commodity_symbol: str
    as_of_date: date
    interpolation_method: str
    points: list[CurvePointResponse]
    knot_count: int
    arbitrage_violations: int


class CommodityResponse(BaseModel):
    symbol: str
    name: str
    asset_class: str
    exchange: str
    contract_size: Decimal
    price_unit: str
    tick_size: Decimal
    contract_months: int
    settlement_type: str

    @field_serializer("contract_size", "tick_size")
    @classmethod
    def ser_decimal(cls, v: Decimal) -> str:
        return str(v)


class SettlementResponse(BaseModel):
    commodity_symbol: str
    contract_month: date
    settlement_date: date
    price: Decimal
    volume: int | None = None
    open_interest: int | None = None

    @field_serializer("price")
    @classmethod
    def ser_price(cls, v: Decimal) -> str:
        return _serialize_decimal(v)


class CrushMarginResponse(BaseModel):
    settlement_date: date
    contract_month: date
    crush_margin: Decimal
    milk_price_cwt: Decimal
    cheese_price_lb: Decimal
    whey_price_lb: Decimal
    cheese_yield: Decimal
    whey_yield: Decimal

    @field_serializer(
        "crush_margin",
        "milk_price_cwt",
        "cheese_price_lb",
        "whey_price_lb",
        "cheese_yield",
        "whey_yield",
    )
    @classmethod
    def ser_decimal(cls, v: Decimal) -> str:
        return _serialize_decimal(v)


class BasisResponse(BaseModel):
    commodity_symbol: str
    settlement_date: date
    front_month_contract: date
    spot_proxy_price: Decimal
    basis: Decimal
    basis_30d_avg: Decimal | None = None
    basis_30d_std: Decimal | None = None

    @field_serializer("spot_proxy_price", "basis")
    @classmethod
    def ser_decimal(cls, v: Decimal) -> str:
        return _serialize_decimal(v)

    @field_serializer("basis_30d_avg", "basis_30d_std")
    @classmethod
    def ser_decimal_opt(cls, v: Decimal | None) -> str | None:
        return _serialize_decimal_optional(v)


class SeasonalityResponse(BaseModel):
    commodity_symbol: str
    settlement_date: date
    contract_month: date
    current_price: Decimal
    historical_avg_price: Decimal
    historical_std: Decimal | None = None
    deviation_pct: Decimal | None = None
    z_score: Decimal | None = None

    @field_serializer("current_price", "historical_avg_price")
    @classmethod
    def ser_decimal(cls, v: Decimal) -> str:
        return _serialize_decimal(v)

    @field_serializer("historical_std", "deviation_pct", "z_score")
    @classmethod
    def ser_decimal_opt(cls, v: Decimal | None) -> str | None:
        return _serialize_decimal_optional(v)


class AnomalyResponse(BaseModel):
    commodity_symbol: str
    settlement_date: date
    contract_month: date
    settlement_price: Decimal
    rolling_30d_avg: Decimal | None = None
    rolling_30d_std: Decimal | None = None
    z_score: Decimal | None = None
    is_anomaly: bool

    @field_serializer("settlement_price")
    @classmethod
    def ser_price(cls, v: Decimal) -> str:
        return _serialize_decimal(v)

    @field_serializer("rolling_30d_avg", "rolling_30d_std", "z_score")
    @classmethod
    def ser_decimal_opt(cls, v: Decimal | None) -> str | None:
        return _serialize_decimal_optional(v)


class TradeSignalResponse(BaseModel):
    signal_id: str
    commodity_symbol: str
    signal_date: date
    direction: str
    confidence: Decimal
    rationale: str
    expires_at: str
    curve_shape: str
    seasonal_deviation_pct: Decimal
    crush_margin_trend: str
    front_month_price: Decimal
    back_month_price: Decimal
    market_driver_bias: str | None = None
    cot_bias: str | None = None

    @field_serializer("confidence", "seasonal_deviation_pct")
    @classmethod
    def ser_decimal_2(cls, v: Decimal) -> str:
        return f"{v:.2f}"

    @field_serializer("front_month_price", "back_month_price")
    @classmethod
    def ser_decimal_price(cls, v: Decimal) -> str:
        return _serialize_decimal(v)


class DislocationResponse(BaseModel):
    dislocation_id: str
    detection_date: date
    instrument_a: str
    instrument_b: str
    spread_name: str
    current_spread: Decimal
    historical_avg_spread: Decimal
    historical_std: Decimal
    z_score: Decimal
    estimated_value_per_unit: Decimal
    suggested_action: str
    expires_at: str

    @field_serializer("current_spread", "historical_avg_spread", "historical_std")
    @classmethod
    def ser_decimal_spread(cls, v: Decimal) -> str:
        return _serialize_decimal(v)

    @field_serializer("z_score")
    @classmethod
    def ser_decimal_z(cls, v: Decimal) -> str:
        return f"{v:.2f}"

    @field_serializer("estimated_value_per_unit")
    @classmethod
    def ser_decimal_value(cls, v: Decimal) -> str:
        return f"{v:.2f}"


class PortfolioPositionResponse(BaseModel):
    commodity_symbol: str
    position_type: str
    contracts: int
    contract_size: Decimal
    entry_price: Decimal

    @field_serializer("contract_size", "entry_price")
    @classmethod
    def ser_decimal(cls, v: Decimal) -> str:
        return _serialize_decimal(v)


class VaRResponse(BaseModel):
    calculation_date: date
    portfolio_value: Decimal
    var_95_1d: Decimal
    var_99_1d: Decimal
    var_95_10d: Decimal
    total_exposure: Decimal
    positions: list[PortfolioPositionResponse]
    worst_case_loss: Decimal
    volatility_window_days: int

    @field_serializer(
        "portfolio_value",
        "var_95_1d",
        "var_99_1d",
        "var_95_10d",
        "total_exposure",
        "worst_case_loss",
    )
    @classmethod
    def ser_decimal(cls, v: Decimal) -> str:
        return f"{v:.2f}"


class VaRHistoryResponse(BaseModel):
    calculation_date: date
    portfolio_value: Decimal
    var_95_1d: Decimal
    var_99_1d: Decimal
    var_95_10d: Decimal
    total_exposure: Decimal

    @field_serializer(
        "portfolio_value",
        "var_95_1d",
        "var_99_1d",
        "var_95_10d",
        "total_exposure",
    )
    @classmethod
    def ser_decimal(cls, v: Decimal) -> str:
        return f"{v:.2f}"


class PricingScenarioResponse(BaseModel):
    scenario_id: str
    product: str
    calculation_date: date
    cost_basis_per_unit: Decimal
    target_margin_pct: Decimal
    recommended_quote: Decimal
    quote_valid_days: int
    milk_cost_per_lb: Decimal
    processing_cost_per_lb: Decimal
    total_cost_per_lb: Decimal
    current_spot_proxy: Decimal
    forward_3mo: Decimal | None = None
    cost_trend: str

    @field_serializer(
        "cost_basis_per_unit",
        "recommended_quote",
        "milk_cost_per_lb",
        "processing_cost_per_lb",
        "total_cost_per_lb",
        "current_spot_proxy",
    )
    @classmethod
    def ser_decimal(cls, v: Decimal) -> str:
        return _serialize_decimal(v)

    @field_serializer("target_margin_pct")
    @classmethod
    def ser_margin(cls, v: Decimal) -> str:
        return f"{v:.2f}"

    @field_serializer("forward_3mo")
    @classmethod
    def ser_forward(cls, v: Decimal | None) -> str | None:
        return _serialize_decimal_optional(v)


class FeedCostResponse(BaseModel):
    observation_date: date
    commodity: str
    price_per_metric_ton: Decimal
    approx_price_per_bushel: Decimal | None = None
    approx_price_per_short_ton: Decimal | None = None
    mom_change_pct: Decimal | None = None

    @field_serializer("price_per_metric_ton")
    @classmethod
    def ser_price(cls, v: Decimal) -> str:
        return f"{v:.2f}"

    @field_serializer("approx_price_per_bushel", "approx_price_per_short_ton", "mom_change_pct")
    @classmethod
    def ser_decimal_opt(cls, v: Decimal | None) -> str | None:
        if v is None:
            return None
        return f"{v:.4f}"


class FeedCostIndexResponse(BaseModel):
    observation_date: date
    corn_per_bushel: Decimal
    meal_per_short_ton: Decimal
    monthly_feed_cost_per_cow: Decimal
    prev_month_cost: Decimal | None = None
    prev_year_cost: Decimal | None = None
    mom_change_pct: Decimal | None = None
    yoy_change_pct: Decimal | None = None
    trailing_12mo_avg: Decimal | None = None
    cost_regime: str

    @field_serializer("corn_per_bushel", "meal_per_short_ton", "monthly_feed_cost_per_cow")
    @classmethod
    def ser_decimal(cls, v: Decimal) -> str:
        return f"{v:.2f}"

    @field_serializer(
        "prev_month_cost",
        "prev_year_cost",
        "mom_change_pct",
        "yoy_change_pct",
        "trailing_12mo_avg",
    )
    @classmethod
    def ser_decimal_opt(cls, v: Decimal | None) -> str | None:
        if v is None:
            return None
        return f"{v:.2f}"


class ColdStorageResponse(BaseModel):
    commodity_desc: str
    report_date: date
    stocks_lbs: int
    mom_change_lbs: int | None = None
    mom_change_pct: Decimal | None = None
    yoy_change_lbs: int | None = None
    yoy_change_pct: Decimal | None = None
    vs_seasonal_avg_pct: Decimal | None = None
    trend: str

    @field_serializer("mom_change_pct", "yoy_change_pct", "vs_seasonal_avg_pct")
    @classmethod
    def ser_decimal_opt(cls, v: Decimal | None) -> str | None:
        if v is None:
            return None
        return f"{v:.2f}"


class NDPSRSpotResponse(BaseModel):
    commodity_symbol: str
    commodity_name: str
    report_date: date
    spot_price: Decimal
    pop_change_pct: Decimal | None = None
    rolling_4period_avg: Decimal | None = None

    @field_serializer("spot_price")
    @classmethod
    def ser_price(cls, v: Decimal) -> str:
        return _serialize_decimal(v)

    @field_serializer("pop_change_pct", "rolling_4period_avg")
    @classmethod
    def ser_decimal_opt(cls, v: Decimal | None) -> str | None:
        return _serialize_decimal_optional(v)


class NDPSRBasisResponse(BaseModel):
    commodity_symbol: str
    report_date: date
    ndpsr_spot: Decimal
    cme_futures: Decimal
    basis: Decimal
    rolling_basis_avg: Decimal | None = None
    rolling_basis_std: Decimal | None = None

    @field_serializer("ndpsr_spot", "cme_futures", "basis")
    @classmethod
    def ser_decimal(cls, v: Decimal) -> str:
        return _serialize_decimal(v)

    @field_serializer("rolling_basis_avg", "rolling_basis_std")
    @classmethod
    def ser_decimal_opt(cls, v: Decimal | None) -> str | None:
        return _serialize_decimal_optional(v)


class CorrelationResponse(BaseModel):
    relationship: str
    lag_offset: int
    correlation: Decimal
    sample_size: int
    is_optimal_lag: bool

    @field_serializer("correlation")
    @classmethod
    def ser_correlation(cls, v: Decimal) -> str:
        return f"{v:.4f}"


class MarketDriverResponse(BaseModel):
    driver: str
    affected_instrument: str
    lead_months: int
    correlation: Decimal
    sample_size: int
    indicator_trend_pct: Decimal
    directional_bias: str
    intelligence_summary: str

    @field_serializer("correlation")
    @classmethod
    def ser_correlation(cls, v: Decimal) -> str:
        return f"{v:.4f}"

    @field_serializer("indicator_trend_pct")
    @classmethod
    def ser_trend(cls, v: Decimal) -> str:
        return f"{v:.2f}"


class COTPositioningResponse(BaseModel):
    report_date: date
    commodity: str
    cme_symbol: str
    open_interest: int
    managed_money_net: int
    managed_money_net_pctile: Decimal
    managed_money_net_change: int | None = None
    managed_money_extreme_long: bool
    managed_money_extreme_short: bool
    producer_merchant_net: int
    producer_merchant_net_pctile: Decimal
    producer_merchant_net_change: int | None = None
    producer_merchant_extreme_long: bool
    producer_merchant_extreme_short: bool
    swap_dealer_net: int | None = None
    other_reportable_net: int | None = None
    contrarian_signal: bool | None = None
    directional_bias: str | None = None
    intelligence_summary: str | None = None

    @field_serializer("managed_money_net_pctile", "producer_merchant_net_pctile")
    @classmethod
    def ser_pctile(cls, v: Decimal) -> str:
        return f"{v:.2f}"


class COTSummaryResponse(BaseModel):
    cme_symbol: str
    commodity: str
    report_date: date
    managed_money_net: int
    managed_money_net_pctile: Decimal
    managed_money_extreme_long: bool
    managed_money_extreme_short: bool
    producer_merchant_net: int
    producer_merchant_net_pctile: Decimal
    producer_merchant_extreme_long: bool
    producer_merchant_extreme_short: bool
    contrarian_signal: bool
    directional_bias: str
    intelligence_summary: str

    @field_serializer("managed_money_net_pctile", "producer_merchant_net_pctile")
    @classmethod
    def ser_pctile(cls, v: Decimal) -> str:
        return f"{v:.2f}"


class PaginatedResponse(BaseModel):
    """Generic paginated wrapper."""

    items: list[Any]
    total: int
    limit: int
    offset: int


class HealthResponse(BaseModel):
    status: str


class ReadyResponse(BaseModel):
    status: str
    database: str
    redis: str


class SourceStatusResponse(BaseModel):
    mode: str
    reason: str | None = None
    last_ingestion: datetime | None = None


class BacktestSummaryResponse(BaseModel):
    model_variant: str
    commodity_symbol: str
    total_signals: int
    buy_count: int
    sell_count: int
    avg_confidence: Decimal
    hit_rate_1d: Decimal | None = None
    hit_rate_5d: Decimal | None = None
    hit_rate_20d: Decimal | None = None
    avg_return_on_hit: Decimal | None = None
    avg_return_on_miss: Decimal | None = None
    sharpe_analog: Decimal | None = None
    improvement_vs_base_1d: Decimal | None = None
    improvement_vs_base_5d: Decimal | None = None
    improvement_vs_base_20d: Decimal | None = None

    @field_serializer("avg_confidence")
    @classmethod
    def ser_confidence(cls, v: Decimal) -> str:
        return f"{v:.3f}"

    @field_serializer(
        "hit_rate_1d",
        "hit_rate_5d",
        "hit_rate_20d",
        "avg_return_on_hit",
        "avg_return_on_miss",
        "sharpe_analog",
        "improvement_vs_base_1d",
        "improvement_vs_base_5d",
        "improvement_vs_base_20d",
    )
    @classmethod
    def ser_decimal_opt(cls, v: Decimal | None) -> str | None:
        if v is None:
            return None
        return f"{v:.4f}"


class BacktestDetailResponse(BaseModel):
    signal_date: date
    commodity_symbol: str
    model_variant: str
    signal_direction: str
    confidence_score: Decimal
    price_at_signal: Decimal
    next_1d_return: Decimal | None = None
    next_5d_return: Decimal | None = None
    next_20d_return: Decimal | None = None
    hit_1d: bool | None = None
    hit_5d: bool | None = None
    hit_20d: bool | None = None
    curve_shape: str
    seasonal_deviation_pct: Decimal
    crush_margin_trend: str
    market_driver_bias: str | None = None
    cot_bias: str | None = None

    @field_serializer("confidence_score", "seasonal_deviation_pct")
    @classmethod
    def ser_decimal_2(cls, v: Decimal) -> str:
        return f"{v:.2f}"

    @field_serializer("price_at_signal")
    @classmethod
    def ser_price(cls, v: Decimal) -> str:
        return _serialize_decimal(v)

    @field_serializer("next_1d_return", "next_5d_return", "next_20d_return")
    @classmethod
    def ser_return_opt(cls, v: Decimal | None) -> str | None:
        if v is None:
            return None
        return f"{v:.4f}"
