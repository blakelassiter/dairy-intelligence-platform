"""Shared test fixtures for the dairy intelligence platform."""

import datetime
from decimal import Decimal

import pytest

from src.core.config import Settings
from src.models.pydantic.commodities import CommoditySpec
from src.models.pydantic.settlements import SettlementPrice


@pytest.fixture
def test_settings() -> Settings:
    """Settings configured for testing (seed mode, no live API calls)."""
    return Settings(
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_dairy_intel",
        database_url_sync="postgresql://test:test@localhost:5432/test_dairy_intel",
        redis_url="redis://localhost:6379/1",
        data_source_mode="seed",
        log_format="console",
        log_level="DEBUG",
    )


@pytest.fixture
def class_iii_spec() -> CommoditySpec:
    """Class III Milk futures spec for testing."""
    return CommoditySpec(
        symbol="DC",
        name="Class III Milk",
        asset_class="dairy",
        exchange="CME",
        contract_size=Decimal("200000"),
        price_unit="$/cwt",
        tick_size=Decimal("0.01"),
        contract_months=24,
        settlement_type="cash",
    )


@pytest.fixture
def sample_settlement() -> SettlementPrice:
    """A sample settlement price for testing."""
    return SettlementPrice(
        commodity_symbol="DC",
        contract_month=datetime.date(2025, 11, 1),
        settlement_date=datetime.date(2025, 10, 15),
        price=Decimal("18.50"),
        volume=2500,
        open_interest=8000,
    )


@pytest.fixture
def sample_settlement_date() -> datetime.date:
    """A standard test settlement date."""
    return datetime.date(2025, 10, 15)


@pytest.fixture
def sample_contract_month() -> datetime.date:
    """A standard test contract month (first of month)."""
    return datetime.date(2025, 11, 1)
