"""Pydantic models for settlement price data."""

import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class SettlementPrice(BaseModel):
    """A single settlement price for a futures contract.

    Strict mode ensures no silent type coercion - passing a float
    where Decimal is expected raises a validation error.
    """

    model_config = ConfigDict(strict=True)

    commodity_symbol: str = Field(..., description="CME product symbol (e.g. DC, CSC, CB)")
    contract_month: datetime.date = Field(
        ..., description="Contract delivery month (first day of month)"
    )
    settlement_date: datetime.date = Field(..., description="Date of the settlement")
    price: Decimal = Field(..., description="Settlement price as exact decimal - NEVER float")
    volume: int | None = Field(default=None, description="Number of contracts traded")
    open_interest: int | None = Field(default=None, description="Open interest at end of day")
