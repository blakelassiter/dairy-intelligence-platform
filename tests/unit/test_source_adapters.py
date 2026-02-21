"""Unit tests for source adapters.

Tests seed adapters against actual CSV files and mocks httpx for USDA NASS client.
"""

import asyncio
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from src.models.pydantic.fred import FREDObservation
from src.models.pydantic.settlements import SettlementPrice
from src.models.pydantic.usda import USDARecord
from src.sources.seed.file_source import SeedFREDSource, SeedSettlementSource, SeedUSDASource

# Path to seed data
SEED_DIR = Path(__file__).parent.parent.parent / "data" / "seed"


def run_async(coro):
    """Helper to run async functions in sync tests."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class TestSeedSettlementSource:
    """Test SeedSettlementSource reads CSV and returns SettlementPrice models."""

    def test_returns_settlement_prices(self):
        source = SeedSettlementSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_settlements("DC", date(2024, 8, 1), date(2026, 2, 18)))
        assert len(results) > 0
        assert all(isinstance(r, SettlementPrice) for r in results)

    def test_correct_types(self):
        source = SeedSettlementSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_settlements("DC", date(2024, 8, 1), date(2024, 8, 31)))
        first = results[0]
        assert isinstance(first.price, Decimal)
        assert isinstance(first.settlement_date, date)
        assert isinstance(first.contract_month, date)
        assert isinstance(first.volume, int)
        assert isinstance(first.open_interest, int)

    def test_filters_by_date_range(self):
        source = SeedSettlementSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_settlements("DC", date(2024, 8, 1), date(2024, 8, 1)))
        assert all(r.settlement_date == date(2024, 8, 1) for r in results)

    def test_returns_empty_for_missing_symbol(self):
        source = SeedSettlementSource(data_dir=SEED_DIR)
        results = run_async(
            source.fetch_settlements("INVALID", date(2025, 7, 1), date(2025, 12, 31))
        )
        assert results == []

    def test_all_dairy_symbols_have_data(self):
        source = SeedSettlementSource(data_dir=SEED_DIR)
        for symbol in ["DC", "GDK", "CSC", "BLK", "CB", "GNF", "DY"]:
            results = run_async(
                source.fetch_settlements(symbol, date(2024, 8, 1), date(2026, 2, 18))
            )
            assert len(results) > 0, f"No data for {symbol}"


class TestSeedUSDASource:
    """Test SeedUSDASource reads CSV and returns USDARecord models."""

    def test_returns_production_records(self):
        source = SeedUSDASource(data_dir=SEED_DIR)
        results = run_async(source.fetch_dairy_production(2024, 2026))
        assert len(results) > 0
        assert all(isinstance(r, USDARecord) for r in results)

    def test_returns_price_records(self):
        source = SeedUSDASource(data_dir=SEED_DIR)
        results = run_async(source.fetch_dairy_prices(2024, 2026))
        assert len(results) > 0
        assert all(isinstance(r, USDARecord) for r in results)

    def test_production_records_are_production(self):
        source = SeedUSDASource(data_dir=SEED_DIR)
        results = run_async(source.fetch_dairy_production(2024, 2026))
        assert all(r.statisticcat_desc == "PRODUCTION" for r in results)

    def test_price_records_are_price_received(self):
        source = SeedUSDASource(data_dir=SEED_DIR)
        results = run_async(source.fetch_dairy_prices(2024, 2026))
        assert all(r.statisticcat_desc == "PRICE RECEIVED" for r in results)

    def test_production_values_are_decimal(self):
        source = SeedUSDASource(data_dir=SEED_DIR)
        results = run_async(source.fetch_dairy_production(2024, 2026))
        for r in results:
            if r.value is not None:
                assert isinstance(r.value, Decimal)


class TestSeedFREDSource:
    """Test SeedFREDSource reads CSV and returns FREDObservation models."""

    def test_returns_observations(self):
        source = SeedFREDSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_series("DGS10", date(2024, 8, 1), date(2026, 2, 18)))
        assert len(results) > 0
        assert all(isinstance(r, FREDObservation) for r in results)

    def test_correct_types(self):
        source = SeedFREDSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_series("DGS10", date(2024, 8, 1), date(2024, 8, 31)))
        first = results[0]
        assert isinstance(first.value, Decimal)
        assert isinstance(first.observation_date, date)
        assert first.series_id == "DGS10"

    def test_filters_by_series_id(self):
        source = SeedFREDSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_series("DGS3MO", date(2024, 8, 1), date(2026, 2, 18)))
        assert all(r.series_id == "DGS3MO" for r in results)

    def test_all_treasury_series_have_data(self):
        source = SeedFREDSource(data_dir=SEED_DIR)
        for series_id in ["DGS3MO", "DGS1", "DGS2", "DGS5", "DGS10"]:
            results = run_async(source.fetch_series(series_id, date(2024, 8, 1), date(2026, 2, 18)))
            assert len(results) > 0, f"No data for {series_id}"


class TestUSDANASSClientMocked:
    """Test USDA NASS client with mocked httpx responses."""

    def test_successful_response_parsing(self):
        from src.sources.usda.nass import USDANASSClient

        client = USDANASSClient(api_key="test_key")

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.is_success = True
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "data": [
                {
                    "commodity_desc": "MILK",
                    "statisticcat_desc": "PRODUCTION",
                    "unit_desc": "LB",
                    "state_name": "CALIFORNIA",
                    "year": "2025",
                    "freq_desc": "MONTHLY",
                    "reference_period_desc": "JAN",
                    "Value": "3,500,000,000",
                    "source_desc": "SURVEY",
                }
            ]
        }

        mock_http_client = AsyncMock()
        mock_http_client.get = AsyncMock(return_value=mock_response)
        client._client = mock_http_client

        results = run_async(client.fetch_dairy_production(2025, 2025))
        assert len(results) == 1
        assert results[0].commodity_desc == "MILK"
        assert results[0].value == Decimal("3500000000")

    @patch("src.core.retry.asyncio.sleep", new_callable=AsyncMock)
    def test_retry_on_500_error(self, mock_sleep):
        import httpx

        from src.sources.usda.nass import USDANASSClient

        client = USDANASSClient(api_key="test_key")

        # First call returns 500, second succeeds
        mock_error_response = MagicMock()
        mock_error_response.status_code = 500
        mock_error_response.is_success = False
        mock_error_response.reason_phrase = "Internal Server Error"
        mock_error_response.headers = {}
        mock_error_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Server Error", request=MagicMock(), response=mock_error_response
        )

        mock_success_response = MagicMock()
        mock_success_response.status_code = 200
        mock_success_response.is_success = True
        mock_success_response.raise_for_status = MagicMock()
        mock_success_response.json.return_value = {"data": []}

        mock_http_client = AsyncMock()
        mock_http_client.get = AsyncMock(side_effect=[mock_error_response, mock_success_response])
        client._client = mock_http_client

        results = run_async(client.fetch_dairy_production(2025, 2025))
        assert results == []
        assert mock_http_client.get.call_count == 2
