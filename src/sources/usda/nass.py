"""USDA NASS Quick Stats API client.

Async HTTP client with retry logic and pagination handling.
Base URL: https://quickstats.nass.usda.gov/api/api_GET/
"""

import asyncio

import httpx
import structlog

from src.core.retry import PermanentHTTPError, httpx_request_with_retry
from src.models.pydantic.usda import USDARecord

logger = structlog.get_logger(__name__)

BASE_URL = "https://quickstats.nass.usda.gov/api/api_GET/"

# NASS API returns max 50,000 records per query
MAX_RECORDS_PER_QUERY = 50_000

REQUEST_TIMEOUT = 30.0


class USDANASSClient:
    """Async client for the USDA NASS Quick Stats API."""

    def __init__(self, api_key: str) -> None:
        # NASS api_GET endpoint requires lowercase API keys
        self.api_key = api_key.lower()
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=REQUEST_TIMEOUT)
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _request_with_retry(self, params: dict[str, str]) -> list[dict[str, str]]:
        """Make a request with retry. Delegates to shared retry utility."""
        client = await self._get_client()
        params["key"] = self.api_key
        params["format"] = "JSON"

        response = await httpx_request_with_retry(
            client,
            BASE_URL,
            params=params,
            source_name="usda_nass",
        )
        data = response.json()
        result: list[dict[str, str]] = data.get("data", [])
        return result

    async def _fetch_by_year_range(
        self,
        base_params: dict[str, str],
        start_year: int,
        end_year: int,
    ) -> list[dict[str, str]]:
        """Fetch data with year-based pagination to stay under 50K limit.

        NASS returns HTTP 400 when no data exists for a given year (e.g. a
        future year that hasn't been published yet). This is a permanent
        error - the request is valid but no data exists. Treated as an
        empty result rather than a fatal error.
        """
        all_records: list[dict[str, str]] = []

        for idx, year in enumerate(range(start_year, end_year + 1)):
            if idx > 0:
                await asyncio.sleep(1.0)
            params = {**base_params, "year": str(year)}
            try:
                records = await self._request_with_retry(params)
            except PermanentHTTPError as exc:
                if exc.status_code == 400:
                    logger.debug(
                        "usda_nass_year_no_data",
                        year=year,
                        detail="No data for this year (expected for current/future years)",
                    )
                    continue
                raise
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 400:
                    logger.debug(
                        "usda_nass_year_no_data",
                        year=year,
                        detail="No data for this year (expected for current/future years)",
                    )
                    continue
                raise
            all_records.extend(records)
            logger.info(
                "usda_nass_year_fetched",
                year=year,
                record_count=len(records),
            )

        return all_records

    def _raw_to_usda_records(self, raw_records: list[dict[str, str]]) -> list[USDARecord]:
        """Convert raw API response dicts to USDARecord models."""
        results: list[USDARecord] = []
        for raw in raw_records:
            try:
                record = USDARecord(
                    commodity_desc=raw.get("commodity_desc", ""),
                    short_desc=raw.get("short_desc", ""),
                    statisticcat_desc=raw.get("statisticcat_desc", ""),
                    unit_desc=raw.get("unit_desc", ""),
                    state_name=raw.get("state_name"),
                    year=int(raw.get("year", "0")),
                    freq_desc=raw.get("freq_desc", ""),
                    reference_period_desc=raw.get("reference_period_desc", ""),
                    raw_value=raw.get("Value", raw.get("value", "")),
                    source_desc=raw.get("source_desc", "SURVEY"),
                )
                results.append(record)
            except Exception:
                logger.warning(
                    "usda_nass_record_parse_error",
                    raw_record=raw,
                    exc_info=True,
                )
        return results

    async def fetch_dairy_production(self, start_year: int, end_year: int) -> list[USDARecord]:
        """Fetch monthly milk production data."""
        params = {
            "source_desc": "SURVEY",
            "sector_desc": "ANIMALS & PRODUCTS",
            "group_desc": "DAIRY",
            "commodity_desc": "MILK",
            "statisticcat_desc": "PRODUCTION",
            "freq_desc": "MONTHLY",
        }
        raw_records = await self._fetch_by_year_range(params, start_year, end_year)
        return self._raw_to_usda_records(raw_records)

    async def fetch_dairy_prices(self, start_year: int, end_year: int) -> list[USDARecord]:
        """Fetch monthly dairy price received data."""
        params = {
            "source_desc": "SURVEY",
            "sector_desc": "ANIMALS & PRODUCTS",
            "group_desc": "DAIRY",
            "commodity_desc": "MILK",
            "statisticcat_desc": "PRICE RECEIVED",
            "freq_desc": "MONTHLY",
        }
        raw_records = await self._fetch_by_year_range(params, start_year, end_year)
        return self._raw_to_usda_records(raw_records)

    async def fetch_cold_storage(self, start_year: int, end_year: int) -> list[USDARecord]:
        """Fetch cold storage inventory data for dairy commodities.

        NASS stores cold storage as point-in-time STOCKS data with
        reference periods like 'END OF JAN', 'END OF FEB', etc.
        """
        params = {
            "source_desc": "SURVEY",
            "sector_desc": "ANIMALS & PRODUCTS",
            "group_desc": "DAIRY",
            "statisticcat_desc": "STOCKS",
            "agg_level_desc": "NATIONAL",
            "freq_desc": "POINT IN TIME",
        }
        raw_records = await self._fetch_by_year_range(params, start_year, end_year)
        return self._raw_to_usda_records(raw_records)

    async def fetch_ndpsr_prices(self, start_year: int, end_year: int) -> list[USDARecord]:
        """Fetch dairy spot prices from NASS PRICE RECEIVED data.

        Only MILK and WHEY have current PRICE RECEIVED data in NASS.
        CHEESE and BUTTER PRICE RECEIVED was discontinued after 2012,
        and NONFAT DRY MILK is not a valid NASS commodity.
        """
        commodities = ["MILK", "WHEY"]
        all_records: list[USDARecord] = []

        for commodity in commodities:
            params = {
                "source_desc": "SURVEY",
                "sector_desc": "ANIMALS & PRODUCTS",
                "group_desc": "DAIRY",
                "commodity_desc": commodity,
                "statisticcat_desc": "PRICE RECEIVED",
                "agg_level_desc": "NATIONAL",
                "freq_desc": "MONTHLY",
            }
            raw_records = await self._fetch_by_year_range(params, start_year, end_year)
            all_records.extend(self._raw_to_usda_records(raw_records))

        return all_records

    async def fetch_raw_json(
        self,
        params: dict[str, str],
        start_year: int,
        end_year: int,
    ) -> list[dict[str, str]]:
        """Fetch raw JSON for Dagster to store as JSONB."""
        return await self._fetch_by_year_range(params, start_year, end_year)
