"""USDA AMS DataMart API client for NDPSR and FMMO class prices.

Fetches weekly NDPSR dairy spot prices (report 2993) and monthly
Class III/IV milk prices (report 2991) from the Agricultural Marketing
Service public API. No API key required.

Base URL: https://mpr.datamart.ams.usda.gov/services/v1.1/reports
Date ranges limited to 180 days per request; the client paginates
automatically for longer windows.
"""

import asyncio
from datetime import date, timedelta
from typing import Any
from urllib.parse import quote

import httpx
import structlog

from src.core.retry import PermanentHTTPError, httpx_request_with_retry

logger = structlog.get_logger(__name__)

AMS_BASE_URL = "https://mpr.datamart.ams.usda.gov/services/v1.1/reports"

NDPSR_REPORT_ID = "2993"
FMMO_REPORT_ID = "2991"

# Max date span per request (AMS limitation)
MAX_DATE_SPAN_DAYS = 180

REQUEST_TIMEOUT = 30.0

# NDPSR sub-report definitions with field mappings
NDPSR_PRODUCTS: dict[str, dict[str, str]] = {
    "butter": {
        "section": "Butter Prices and Sales",
        "price_field": "Butter_Price",
        "sales_field": "Butter_Sales",
    },
    "cheddar_blocks": {
        "section": "40 Pound Block Cheddar Cheese Prices and Sales",
        "price_field": "cheese_40_Price",
        "sales_field": "cheese_40_Sales",
    },
    "cheddar_barrels": {
        "section": "500 Pound Barrel Cheddar Cheese Prices, Sales, and Moisture Content",
        "price_field": "cheese_500_Wtd_Price",
        "sales_field": "cheese_500_Sales",
    },
    "dry_whey": {
        "section": "Dry Whey Prices and Sales",
        "price_field": "whey_Price",
        "sales_field": "whey_Sales",
    },
    "nfdm": {
        "section": "Nonfat Dry Milk Prices and Sales",
        "price_field": "nonfat_milk_Price",
        "sales_field": "nonfat_milk_Sales",
    },
}

# FMMO class price fields from report 2991
FMMO_PRICE_FIELDS: dict[str, str] = {
    "class_iii": "class_3_Price",
    "class_iv": "class_4_Price",
}

# Month abbreviation to number mapping for report 2991
_MONTH_MAP: dict[str, int] = {
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "May": 5,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12,
}


def _parse_ams_date(date_str: str) -> date | None:
    """Parse MM/DD/YYYY date string from AMS API."""
    try:
        parts = date_str.strip().split("/")
        return date(int(parts[2]), int(parts[0]), int(parts[1]))
    except (ValueError, IndexError):
        return None


def _parse_sales(sales_str: str | None) -> int | None:
    """Parse comma-formatted sales volume string."""
    if not sales_str:
        return None
    try:
        return int(sales_str.replace(",", ""))
    except ValueError:
        return None


def _date_windows(start_date: date, end_date: date) -> list[tuple[date, date]]:
    """Split a date range into 180-day windows for API pagination."""
    windows: list[tuple[date, date]] = []
    current = start_date
    while current <= end_date:
        window_end = min(current + timedelta(days=MAX_DATE_SPAN_DAYS - 1), end_date)
        windows.append((current, window_end))
        current = window_end + timedelta(days=1)
    return windows


class AMSDataMartClient:
    """Client for the USDA AMS DataMart API (NDPSR and FMMO prices)."""

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=REQUEST_TIMEOUT)
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _request_with_retry(
        self,
        url: str,
        params: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        """Make a GET request with retry. Delegates to shared retry utility."""
        client = await self._get_client()

        response = await httpx_request_with_retry(
            client,
            url,
            params=params,
            source_name="ams",
        )
        data = response.json()
        if isinstance(data, dict):
            results: list[dict[str, Any]] = data.get("results", [])
            return results
        if isinstance(data, list):
            return data
        logger.warning(
            "ams_unexpected_response",
            response_type=type(data).__name__,
            body=str(data)[:200],
        )
        return []

    async def _fetch_paginated(
        self,
        report_id: str,
        section: str,
        start_date: date,
        end_date: date,
    ) -> list[dict[str, Any]]:
        """Fetch records across multiple 180-day windows."""
        encoded_section = quote(section, safe="")
        base_url = f"{AMS_BASE_URL}/{report_id}/{encoded_section}"

        all_records: list[dict[str, Any]] = []
        windows = _date_windows(start_date, end_date)

        for i, (win_start, win_end) in enumerate(windows):
            if i > 0:
                await asyncio.sleep(0.5)

            date_filter = (
                f"published_date={win_start.strftime('%m/%d/%Y')}:{win_end.strftime('%m/%d/%Y')}"
            )
            params = {"q": date_filter, "sort": "published_date"}

            try:
                records = await self._request_with_retry(base_url, params)
            except PermanentHTTPError as exc:
                if exc.status_code == 404:
                    logger.info(
                        "ams_section_not_found",
                        report_id=report_id,
                        section=section,
                    )
                    return []
                raise
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 404:
                    logger.info(
                        "ams_section_not_found",
                        report_id=report_id,
                        section=section,
                    )
                    return []
                raise

            all_records.extend(records)
            logger.info(
                "ams_window_fetched",
                section=section,
                window_start=win_start.isoformat(),
                window_end=win_end.isoformat(),
                record_count=len(records),
            )

        return all_records

    def _parse_ndpsr_records(
        self,
        raw_records: list[dict[str, Any]],
        product_key: str,
        product_config: dict[str, str],
    ) -> list[dict[str, Any]]:
        """Parse NDPSR sub-report records into normalized dicts."""
        results: list[dict[str, Any]] = []
        price_field = product_config["price_field"]
        sales_field = product_config["sales_field"]

        for raw in raw_records:
            # Use "Week Ending Date" (the actual data week), not "week_ending_date"
            date_str = raw.get("Week Ending Date") or raw.get("week_ending_date")
            if not date_str:
                continue

            report_date = _parse_ams_date(date_str)
            if report_date is None:
                continue

            price_str = raw.get(price_field)
            if not price_str:
                continue

            try:
                price = float(price_str)
            except (ValueError, TypeError):
                continue

            sales = _parse_sales(raw.get(sales_field))

            results.append(
                {
                    "source_report": "ndpsr",
                    "report_id": NDPSR_REPORT_ID,
                    "product": product_key,
                    "report_date": report_date.isoformat(),
                    "price": str(price),
                    "sales_volume": sales,
                    "unit": "$/lb",
                    "frequency": "weekly",
                }
            )

        return results

    def _parse_fmmo_records(self, raw_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Parse FMMO class/component price records from report 2991."""
        results: list[dict[str, Any]] = []

        for raw in raw_records:
            report_year = raw.get("report_year")
            report_month = raw.get("report_month")

            if not report_year or not report_month:
                continue

            month_num = _MONTH_MAP.get(str(report_month))
            if month_num is None:
                continue

            try:
                report_date = date(int(report_year), month_num, 1)
            except (ValueError, TypeError):
                continue

            for product_key, price_field in FMMO_PRICE_FIELDS.items():
                price_str = raw.get(price_field)
                if not price_str:
                    continue

                try:
                    price = float(price_str)
                except (ValueError, TypeError):
                    continue

                results.append(
                    {
                        "source_report": "fmmo",
                        "report_id": FMMO_REPORT_ID,
                        "product": product_key,
                        "report_date": report_date.isoformat(),
                        "price": str(price),
                        "sales_volume": None,
                        "unit": "$/cwt",
                        "frequency": "monthly",
                    }
                )

        return results

    async def fetch_ndpsr_prices(self, start_date: date, end_date: date) -> list[dict[str, Any]]:
        """Fetch weekly NDPSR prices for all 5 dairy products."""
        all_records: list[dict[str, Any]] = []

        for product_key, config in NDPSR_PRODUCTS.items():
            raw = await self._fetch_paginated(
                NDPSR_REPORT_ID,
                config["section"],
                start_date,
                end_date,
            )
            parsed = self._parse_ndpsr_records(raw, product_key, config)
            all_records.extend(parsed)
            logger.info(
                "ams_ndpsr_product_fetched",
                product=product_key,
                record_count=len(parsed),
            )

        return all_records

    async def fetch_fmmo_prices(self, start_date: date, end_date: date) -> list[dict[str, Any]]:
        """Fetch monthly Class III and Class IV prices from FMMO report."""
        raw = await self._fetch_paginated(
            FMMO_REPORT_ID,
            "Detail",
            start_date,
            end_date,
        )
        parsed = self._parse_fmmo_records(raw)
        logger.info(
            "ams_fmmo_fetched",
            record_count=len(parsed),
        )
        return parsed

    async def fetch_all_prices(self, start_date: date, end_date: date) -> list[dict[str, Any]]:
        """Fetch all NDPSR + FMMO prices in a single call."""
        ndpsr = await self.fetch_ndpsr_prices(start_date, end_date)
        fmmo = await self.fetch_fmmo_prices(start_date, end_date)
        return ndpsr + fmmo
