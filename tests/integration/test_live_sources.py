"""Live integration tests that hit real external APIs.

These tests are marked with @pytest.mark.live and are excluded from
the default test run. Run with: uv run pytest -m live -v

Each test requires the corresponding API key (via .env or environment)
and will skip automatically if the key is missing.
"""

from datetime import date, timedelta

import pytest

from src.core.config import get_settings

pytestmark = pytest.mark.live

_settings = get_settings()


@pytest.fixture
def usda_api_key() -> str:
    key = _settings.usda_nass_api_key
    if not key:
        pytest.skip("USDA_NASS_API_KEY not set")
    return key


@pytest.fixture
def fred_api_key() -> str:
    key = _settings.fred_api_key
    if not key:
        pytest.skip("FRED_API_KEY not set")
    return key


@pytest.fixture
def eia_api_key() -> str:
    key = _settings.eia_api_key
    if not key:
        pytest.skip("EIA_API_KEY not set")
    return key


async def test_usda_nass_fetches_real_data(usda_api_key: str) -> None:
    """Verify USDA NASS returns production data for the current year."""
    from src.sources.usda.nass import USDANASSClient

    client = USDANASSClient(api_key=usda_api_key)
    try:
        current_year = date.today().year
        records = await client.fetch_dairy_production(current_year - 1, current_year)
        assert len(records) > 0, "Expected at least one USDA production record"
        assert all(r.year >= current_year - 1 for r in records)
    finally:
        await client.close()


async def test_fred_fetches_real_treasury_rates(fred_api_key: str) -> None:
    """Verify FRED returns recent treasury rate observations."""
    from src.sources.fred.client import FREDClient

    client = FREDClient(api_key=fred_api_key)
    end_date = date.today()
    start_date = end_date - timedelta(days=30)
    observations = await client.fetch_series("DGS10", start_date, end_date)
    assert len(observations) > 0, "Expected at least one FRED observation"
    assert all(obs.observation_date >= start_date for obs in observations)


async def test_eia_fetches_real_energy_data(eia_api_key: str) -> None:
    """Verify EIA returns recent WTI crude oil prices."""
    from src.sources.eia.client import EIAClient

    client = EIAClient(api_key=eia_api_key)
    try:
        end_date = date.today()
        start_date = end_date - timedelta(days=30)
        observations = await client.fetch_energy_prices("CL", start_date, end_date)
        assert len(observations) > 0, "Expected at least one EIA observation"
        assert all(obs.period >= start_date for obs in observations)
    finally:
        await client.close()
