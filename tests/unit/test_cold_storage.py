"""Unit tests for cold storage inventory analysis and seed data parsing."""

import asyncio
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from src.models.pydantic.usda import USDARecord
from src.sources.seed.file_source import SeedUSDASource

# Path to seed data
SEED_DIR = Path(__file__).parent.parent.parent / "data" / "seed"


def run_async(coro):
    """Helper to run async functions in sync tests."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ── Month-over-month calculation tests ───────────────────────────────────


def _calculate_mom_change_pct(
    current: int,
    previous: int,
) -> Decimal:
    """Replicate the MoM percentage change from the dbt model."""
    return Decimal(str(round((current - previous) / previous * 100, 2)))


def test_mom_increase() -> None:
    """Stocks went from 1.3B to 1.35B = +3.85% increase."""
    pct = _calculate_mom_change_pct(1_350_000_000, 1_300_000_000)
    assert pct == Decimal("3.85")


def test_mom_decrease() -> None:
    """Stocks went from 1.4B to 1.35B = -3.57% decrease."""
    pct = _calculate_mom_change_pct(1_350_000_000, 1_400_000_000)
    assert pct == Decimal("-3.57")


def test_mom_no_change() -> None:
    """Same stocks = 0% change."""
    pct = _calculate_mom_change_pct(1_300_000_000, 1_300_000_000)
    assert pct == Decimal("0")


# ── Year-over-year calculation tests ─────────────────────────────────────


def test_yoy_increase() -> None:
    """YoY increase from 1.3B to 1.4B = +7.69%."""
    pct = _calculate_mom_change_pct(1_400_000_000, 1_300_000_000)
    assert pct == Decimal("7.69")


def test_yoy_decrease() -> None:
    """YoY decrease from 1.4B to 1.3B = -7.14%."""
    pct = _calculate_mom_change_pct(1_300_000_000, 1_400_000_000)
    assert pct == Decimal("-7.14")


# ── Trend detection tests ────────────────────────────────────────────────


def _detect_trend(values: list[int]) -> str:
    """Replicate the trend detection logic from the dbt model.

    Takes the last 4 values (current + 3 prior months).
    Building: 3+ consecutive months increasing.
    Drawing: 3+ consecutive months decreasing.
    Stable: otherwise.
    """
    if len(values) < 4:
        return "stable"
    current, lag1, lag2, lag3 = values[0], values[1], values[2], values[3]
    if current > lag1 > lag2 > lag3:
        return "building"
    if current < lag1 < lag2 < lag3:
        return "drawing"
    return "stable"


def test_trend_building() -> None:
    """4 consecutive increases = building."""
    assert _detect_trend([400, 350, 300, 250]) == "building"


def test_trend_drawing() -> None:
    """4 consecutive decreases = drawing."""
    assert _detect_trend([250, 300, 350, 400]) == "drawing"


def test_trend_stable_mixed() -> None:
    """Mixed direction = stable."""
    assert _detect_trend([350, 300, 350, 300]) == "stable"


def test_trend_stable_flat() -> None:
    """No change = stable."""
    assert _detect_trend([300, 300, 300, 300]) == "stable"


def test_trend_insufficient_data() -> None:
    """Less than 4 data points = stable."""
    assert _detect_trend([300, 250, 200]) == "stable"


def test_trend_partial_increase() -> None:
    """Only 2 months increasing, not 3 = stable."""
    assert _detect_trend([350, 300, 250, 260]) == "stable"


# ── Seasonal average calculation tests ───────────────────────────────────


def _calculate_vs_seasonal_pct(
    current: int,
    seasonal_avg: int,
) -> Decimal:
    """Replicate the seasonal deviation calculation from the dbt model."""
    return Decimal(str(round((current - seasonal_avg) / seasonal_avg * 100, 2)))


def test_above_seasonal_avg() -> None:
    """5% above seasonal average."""
    pct = _calculate_vs_seasonal_pct(1_050_000_000, 1_000_000_000)
    assert pct == Decimal("5.0")


def test_below_seasonal_avg() -> None:
    """5% below seasonal average."""
    pct = _calculate_vs_seasonal_pct(950_000_000, 1_000_000_000)
    assert pct == Decimal("-5.0")


def test_at_seasonal_avg() -> None:
    """At seasonal average = 0%."""
    pct = _calculate_vs_seasonal_pct(1_000_000_000, 1_000_000_000)
    assert pct == Decimal("0")


# ── Seed data tests ──────────────────────────────────────────────────────


class TestSeedColdStorageData:
    """Test that seed CSV data for cold storage is readable and valid."""

    def test_returns_cold_storage_records(self) -> None:
        source = SeedUSDASource(data_dir=SEED_DIR)
        results = run_async(source.fetch_cold_storage(2024, 2026))
        assert len(results) > 0
        assert all(isinstance(r, USDARecord) for r in results)

    def test_all_commodities_have_data(self) -> None:
        source = SeedUSDASource(data_dir=SEED_DIR)
        results = run_async(source.fetch_cold_storage(2024, 2026))
        commodities = {r.commodity_desc for r in results}
        assert "BUTTER" in commodities
        assert "CHEESE - TOTAL" in commodities
        assert "CHEESE - AMERICAN TYPE" in commodities
        assert "CHEESE - OTHER THAN AMERICAN TYPE" in commodities

    def test_records_are_cold_storage(self) -> None:
        source = SeedUSDASource(data_dir=SEED_DIR)
        results = run_async(source.fetch_cold_storage(2024, 2026))
        assert all(r.statisticcat_desc == "STOCKS IN COLD STORAGE" for r in results)

    def test_stocks_values_are_positive(self) -> None:
        source = SeedUSDASource(data_dir=SEED_DIR)
        results = run_async(source.fetch_cold_storage(2024, 2026))
        for r in results:
            if r.value is not None:
                assert r.value > 0, f"Non-positive stock for {r.commodity_desc}"

    def test_butter_record_count(self) -> None:
        """Butter should have 26 months of data (Jan 2024 - Feb 2026)."""
        source = SeedUSDASource(data_dir=SEED_DIR)
        results = run_async(source.fetch_cold_storage(2024, 2026))
        butter = [r for r in results if r.commodity_desc == "BUTTER"]
        assert len(butter) == 26

    def test_year_filter_works(self) -> None:
        source = SeedUSDASource(data_dir=SEED_DIR)
        results = run_async(source.fetch_cold_storage(2025, 2025))
        assert all(r.year == 2025 for r in results)

    def test_existing_dairy_data_unaffected(self) -> None:
        """Verify existing production and price data still works."""
        source = SeedUSDASource(data_dir=SEED_DIR)
        production = run_async(source.fetch_dairy_production(2024, 2026))
        prices = run_async(source.fetch_dairy_prices(2024, 2026))
        assert len(production) > 0
        assert len(prices) > 0


class TestUSDANASSClientColdStorage:
    """Test USDA NASS client cold storage method with mocked responses."""

    def test_cold_storage_query_params(self) -> None:
        from src.sources.usda.nass import USDANASSClient

        client = USDANASSClient(api_key="test_key")

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "data": [
                {
                    "commodity_desc": "BUTTER",
                    "statisticcat_desc": "STOCKS IN COLD STORAGE",
                    "unit_desc": "LB",
                    "state_name": "US TOTAL",
                    "year": "2025",
                    "freq_desc": "MONTHLY",
                    "reference_period_desc": "JAN",
                    "Value": "305,120,000",
                    "source_desc": "SURVEY",
                }
            ]
        }

        mock_http_client = AsyncMock()
        mock_http_client.get = AsyncMock(return_value=mock_response)
        client._client = mock_http_client

        results = run_async(client.fetch_cold_storage(2025, 2025))
        assert len(results) == 1
        assert results[0].commodity_desc == "BUTTER"
        assert results[0].statisticcat_desc == "STOCKS IN COLD STORAGE"
        assert results[0].value == Decimal("305120000")
