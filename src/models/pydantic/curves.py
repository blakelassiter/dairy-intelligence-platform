"""Pydantic models for forward curve data."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CurvePoint(BaseModel):
    """A single point on a forward curve."""

    model_config = ConfigDict(strict=True)

    curve_date: date = Field(..., description="Calendar date for this curve point")
    interpolated_price: Decimal = Field(..., description="Price at this point (DECIMAL(12,6))")
    days_to_delivery: int = Field(..., description="Days from as_of_date to this curve_date")
    is_knot_point: bool = Field(
        ..., description="True if this is an actual settlement, not interpolated"
    )


class ForwardCurve(BaseModel):
    """A complete forward curve for one commodity on one date."""

    model_config = ConfigDict(strict=True)

    commodity_symbol: str = Field(..., description="CME product symbol (e.g. DC, CSC)")
    as_of_date: date = Field(..., description="The settlement date this curve is built from")
    interpolation_method: str = Field(
        ..., description="Interpolation method used (cubic_spline or pchip)"
    )
    points: list[CurvePoint] = Field(..., description="Ordered list of curve points")
    knot_count: int = Field(..., description="Number of actual settlement points used")
    arbitrage_violations: int = Field(..., description="Count of clamped points")


class CurveMetadata(BaseModel):
    """Summary metadata for a cached forward curve."""

    model_config = ConfigDict(strict=True)

    commodity_symbol: str
    as_of_date: date
    interpolation_method: str
    knot_count: int
    total_points: int
    arbitrage_violations: int
    min_price: Decimal
    max_price: Decimal
    cache_key: str
