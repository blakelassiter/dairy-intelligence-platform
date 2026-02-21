"""Pydantic model for FRED economic data observations."""

import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class FREDObservation(BaseModel):
    """A single observation from a FRED data series.

    FRED uses "." for missing values which we convert to None.
    """

    model_config = ConfigDict(strict=True)

    series_id: str = Field(..., description="FRED series identifier (e.g. DGS10)")
    observation_date: datetime.date = Field(..., description="Date of the observation")
    value: Decimal | None = Field(default=None, description="Observation value, None if missing")
