"""EIA API v2 client for energy price data.

Fetches WTI Crude Oil (PET.RWTC.D) and Henry Hub Natural Gas (NG.RNGWHHD.D)
spot prices. Uses the shared retry utility for transient error handling.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

import httpx
import structlog

from src.core.retry import httpx_request_with_retry

logger = structlog.get_logger(__name__)

BASE_URL = "https://api.eia.gov/v2/"

REQUEST_TIMEOUT = 30.0


@dataclass(frozen=True)
class EIASeriesConfig:
    route: str
    name: str
    params: dict[str, str] = field(default_factory=dict)


# Series configuration for energy commodities
# EIA API v2 uses facets[series][] for filtering and data[] for fields
ENERGY_SERIES: dict[str, EIASeriesConfig] = {
    "CL": EIASeriesConfig(
        route="petroleum/pri/spt/data/",
        params={
            "facets[series][]": "RWTC",
            "frequency": "daily",
            "data[]": "value",
            "sort[0][column]": "period",
            "sort[0][direction]": "asc",
        },
        name="WTI Crude Oil Spot",
    ),
    "NG": EIASeriesConfig(
        route="natural-gas/pri/fut/data/",
        params={
            "facets[series][]": "RNGWHHD",
            "frequency": "daily",
            "data[]": "value",
            "sort[0][column]": "period",
            "sort[0][direction]": "asc",
        },
        name="Henry Hub Natural Gas Spot",
    ),
}


class EIAEnergyObservation:
    """A single energy price observation from the EIA API."""

    def __init__(
        self,
        series_id: str,
        period: date,
        value: Decimal | None,
        unit: str,
    ) -> None:
        self.series_id = series_id
        self.period = period
        self.value = value
        self.unit = unit


class EIAClient:
    """Async client for the EIA API v2.

    Fetches energy price data and returns typed observations.
    """

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=REQUEST_TIMEOUT)
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _request_with_retry(self, url: str, params: dict[str, str]) -> dict[str, Any]:
        """Make a request with retry. Delegates to shared retry utility."""
        client = await self._get_client()
        params["api_key"] = self.api_key

        response = await httpx_request_with_retry(
            client,
            url,
            params=params,
            source_name="eia",
        )
        result: dict[str, Any] = response.json()
        return result

    async def fetch_energy_prices(
        self, symbol: str, start_date: date, end_date: date
    ) -> list[EIAEnergyObservation]:
        """Fetch daily spot prices for an energy commodity.

        Args:
            symbol: Commodity symbol (CL for WTI Crude, NG for Henry Hub)
            start_date: Start of date range
            end_date: End of date range

        Returns:
            List of EIAEnergyObservation with daily prices
        """
        series_config = ENERGY_SERIES.get(symbol)
        if series_config is None:
            logger.error("eia_unknown_symbol", symbol=symbol)
            return []

        url = BASE_URL + series_config.route
        params = {
            **series_config.params,
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
        }

        data = await self._request_with_retry(url, params)
        records: list[dict[str, Any]] = data.get("response", {}).get("data", [])

        results: list[EIAEnergyObservation] = []
        for record in records:
            try:
                period_str: str = record.get("period", "")
                obs_value: Decimal | None = None
                raw_value = record.get("value")
                if raw_value is not None and str(raw_value) not in ("", "null"):
                    obs_value = Decimal(str(raw_value))

                results.append(
                    EIAEnergyObservation(
                        series_id=symbol,
                        period=date.fromisoformat(period_str),
                        value=obs_value,
                        unit=record.get("units", record.get("unit", "unknown")),
                    )
                )
            except Exception:
                logger.warning(
                    "eia_record_parse_error",
                    record=record,
                    exc_info=True,
                )

        logger.info(
            "eia_series_fetched",
            symbol=symbol,
            name=series_config.name,
            record_count=len(results),
        )
        return results

    async def fetch_raw_json(
        self, symbol: str, start_date: date, end_date: date
    ) -> list[dict[str, Any]]:
        """Fetch raw JSON records for Dagster to store as JSONB."""
        series_config = ENERGY_SERIES.get(symbol)
        if series_config is None:
            return []

        url = BASE_URL + series_config.route
        params = {
            **series_config.params,
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
        }

        data = await self._request_with_retry(url, params)
        result: list[dict[str, Any]] = data.get("response", {}).get("data", [])
        return result
