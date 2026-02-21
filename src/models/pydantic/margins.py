"""Pydantic models for crush margin and basis calculations."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CrushMargin(BaseModel):
    """Milk crush margin calculation for one contract month."""

    model_config = ConfigDict(strict=True)

    calculation_date: date = Field(..., description="Settlement date of the calculation")
    contract_month: date = Field(..., description="Contract delivery month")
    crush_margin: Decimal = Field(..., description="Net crush margin value")
    milk_price: Decimal = Field(..., description="Class III milk price $/cwt")
    cheese_price: Decimal = Field(..., description="Cash-settled cheese price $/lb")
    whey_price: Decimal = Field(..., description="Dry whey price $/lb")
    cheese_yield: Decimal = Field(..., description="Lbs cheese per cwt milk")
    whey_yield: Decimal = Field(..., description="Lbs dry whey per cwt milk")


class BasisCalculation(BaseModel):
    """Basis calculation for a commodity."""

    model_config = ConfigDict(strict=True)

    commodity_symbol: str = Field(..., description="CME product symbol")
    calculation_date: date = Field(..., description="Settlement date")
    spot_price: Decimal = Field(..., description="Front-month futures as spot proxy")
    nearest_futures: Decimal = Field(..., description="Nearest futures settlement price")
    basis: Decimal = Field(..., description="Spot price minus futures price")
    basis_30d_avg: Decimal | None = Field(default=None, description="30-day rolling average basis")
    basis_30d_std: Decimal | None = Field(
        default=None, description="30-day rolling standard deviation"
    )
