"""Pydantic models for commodity specifications."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CommoditySpec(BaseModel):
    """Specification for a commodity futures contract.

    This is the configuration record that makes the engine commodity-agnostic.
    Adding a new commodity means adding a new CommoditySpec, not changing code.
    """

    model_config = ConfigDict(strict=True)

    symbol: str = Field(..., description="Exchange symbol (e.g. DC, CSC)")
    name: str = Field(..., description="Human-readable name")
    asset_class: str = Field(..., description="Asset class grouping (dairy, energy)")
    exchange: str = Field(..., description="Exchange where the contract trades (CME)")
    contract_size: Decimal = Field(..., description="Contract size in price_unit terms")
    price_unit: str = Field(..., description="Unit of price quotation (e.g. $/cwt, $/lb)")
    tick_size: Decimal = Field(..., description="Minimum price increment")
    contract_months: int = Field(..., description="Number of listed contract months")
    settlement_type: str = Field(
        ..., description="Cash-settled or physically delivered (cash, physical)"
    )
