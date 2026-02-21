"""Protocol definitions for data source adapters.

All source adapters (seed, live API clients) implement these protocols.
Dagster assets depend on the protocol, not the concrete implementation,
enabling config-based switching between seed and live modes.
"""

from datetime import date
from typing import Protocol

from src.models.pydantic.fred import FREDObservation
from src.models.pydantic.settlements import SettlementPrice
from src.models.pydantic.usda import USDARecord


class SettlementSource(Protocol):
    """Fetches settlement price data (CME futures)."""

    async def fetch_settlements(
        self, commodity_symbol: str, start_date: date, end_date: date
    ) -> list[SettlementPrice]: ...


class USDASource(Protocol):
    """Fetches USDA dairy report data."""

    async def fetch_dairy_production(self, start_year: int, end_year: int) -> list[USDARecord]: ...

    async def fetch_dairy_prices(self, start_year: int, end_year: int) -> list[USDARecord]: ...


class FREDSource(Protocol):
    """Fetches FRED economic data series."""

    async def fetch_series(
        self, series_id: str, start_date: date, end_date: date
    ) -> list[FREDObservation]: ...
