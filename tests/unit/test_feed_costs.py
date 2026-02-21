"""Unit tests for feed cost calculations and seed data parsing."""

import asyncio
from datetime import date
from decimal import Decimal
from pathlib import Path

from src.sources.seed.file_source import SeedFREDSource

# Path to seed data
SEED_DIR = Path(__file__).parent.parent.parent / "data" / "seed"

# Conversion constants (matching the dbt model)
CORN_BUSHELS_PER_METRIC_TON = Decimal("25.4")
SOYBEAN_BUSHELS_PER_METRIC_TON = Decimal("36.7")
SOYBEAN_MEAL_SHORT_TONS_PER_METRIC_TON = Decimal("1.1023")

# Feed consumption per cow per month
CORN_BUSHELS_PER_COW_MONTH = Decimal("29.5")
MEAL_SHORT_TONS_PER_COW_MONTH = Decimal("0.12")


def run_async(coro):
    """Helper to run async functions in sync tests."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ── Conversion math tests ────────────────────────────────────────────────


def test_corn_metric_ton_to_bushel() -> None:
    """1 metric ton of corn = 25.4 bushels. At $254.00/mt, price = $10.00/bu."""
    price_mt = Decimal("254.00")
    price_bu = price_mt / CORN_BUSHELS_PER_METRIC_TON
    assert price_bu == Decimal("10.00")


def test_soybean_metric_ton_to_bushel() -> None:
    """1 metric ton of soybeans = 36.7 bushels. At $367.00/mt, price = $10.00/bu."""
    price_mt = Decimal("367.00")
    price_bu = price_mt / SOYBEAN_BUSHELS_PER_METRIC_TON
    assert price_bu == Decimal("10.00")


def test_soybean_meal_metric_ton_to_short_ton() -> None:
    """1 metric ton = 1.1023 short tons. At $110.23/mt, price = $100.00/st."""
    price_mt = Decimal("110.23")
    price_st = price_mt / SOYBEAN_MEAL_SHORT_TONS_PER_METRIC_TON
    # Allow small rounding tolerance
    assert abs(price_st - Decimal("100.00")) < Decimal("0.01")


def test_corn_conversion_known_value() -> None:
    """Corn at $215.30/mt should be about $8.476/bu."""
    price_mt = Decimal("215.30")
    price_bu = price_mt / CORN_BUSHELS_PER_METRIC_TON
    assert abs(price_bu - Decimal("8.476")) < Decimal("0.001")


def test_soybean_meal_conversion_known_value() -> None:
    """Soybean meal at $382.50/mt should be about $347.00/st."""
    price_mt = Decimal("382.50")
    price_st = price_mt / SOYBEAN_MEAL_SHORT_TONS_PER_METRIC_TON
    assert abs(price_st - Decimal("347.00")) < Decimal("0.01")


# ── Monthly feed cost calculation tests ──────────────────────────────────


def _calculate_monthly_feed_cost(
    corn_price_per_bushel: Decimal,
    meal_price_per_short_ton: Decimal,
) -> Decimal:
    """Replicate the feed cost formula used in the dbt model."""
    return (
        corn_price_per_bushel * CORN_BUSHELS_PER_COW_MONTH
        + meal_price_per_short_ton * MEAL_SHORT_TONS_PER_COW_MONTH
    )


def test_monthly_feed_cost_calculation() -> None:
    """At corn=$8.00/bu and meal=$350/st:
    Cost = (8.00 * 29.5) + (350 * 0.12) = 236.00 + 42.00 = 278.00
    """
    cost = _calculate_monthly_feed_cost(
        corn_price_per_bushel=Decimal("8.00"),
        meal_price_per_short_ton=Decimal("350.00"),
    )
    assert cost == Decimal("278.00")


def test_monthly_feed_cost_components_sum() -> None:
    """Corn cost + meal cost = total, always."""
    test_cases = [
        (Decimal("6.00"), Decimal("300.00")),
        (Decimal("8.00"), Decimal("400.00")),
        (Decimal("10.00"), Decimal("350.00")),
        (Decimal("4.50"), Decimal("250.00")),
    ]
    for corn_bu, meal_st in test_cases:
        total = _calculate_monthly_feed_cost(corn_bu, meal_st)
        corn_part = corn_bu * CORN_BUSHELS_PER_COW_MONTH
        meal_part = meal_st * MEAL_SHORT_TONS_PER_COW_MONTH
        assert total == corn_part + meal_part


def test_monthly_feed_cost_typical_range() -> None:
    """Typical feed cost should be in a reasonable range ($100 to $500/cow/month)."""
    cost = _calculate_monthly_feed_cost(
        corn_price_per_bushel=Decimal("8.50"),
        meal_price_per_short_ton=Decimal("347.00"),
    )
    assert Decimal("100") < cost < Decimal("500")


# ── Cost regime classification tests ─────────────────────────────────────


def _classify_regime(current_cost: Decimal, trailing_avg: Decimal) -> str:
    """Replicate the regime classification from the dbt model."""
    if current_cost > trailing_avg * Decimal("1.1"):
        return "elevated"
    elif current_cost < trailing_avg * Decimal("0.9"):
        return "depressed"
    return "normal"


def test_regime_elevated() -> None:
    """Cost 15% above average is elevated."""
    regime = _classify_regime(Decimal("230.00"), Decimal("200.00"))
    assert regime == "elevated"


def test_regime_depressed() -> None:
    """Cost 15% below average is depressed."""
    regime = _classify_regime(Decimal("170.00"), Decimal("200.00"))
    assert regime == "depressed"


def test_regime_normal() -> None:
    """Cost within 10% of average is normal."""
    regime = _classify_regime(Decimal("205.00"), Decimal("200.00"))
    assert regime == "normal"


def test_regime_boundary_elevated() -> None:
    """Cost exactly 10% above average is normal (threshold is >10%, not >=)."""
    regime = _classify_regime(Decimal("220.00"), Decimal("200.00"))
    assert regime == "normal"


def test_regime_boundary_depressed() -> None:
    """Cost exactly 10% below average is normal (threshold is <10%, not <=)."""
    regime = _classify_regime(Decimal("180.00"), Decimal("200.00"))
    assert regime == "normal"


# ── Seed data tests ──────────────────────────────────────────────────────


class TestSeedFeedCostData:
    """Test that seed CSV data for feed cost series is readable and valid."""

    def test_all_feed_cost_series_have_data(self) -> None:
        source = SeedFREDSource(data_dir=SEED_DIR)
        for series_id in ["PMAIZMTUSDM", "PSOYBUSDM", "PSMEAUSDM", "WPU012202", "WPU01830131"]:
            results = run_async(source.fetch_series(series_id, date(2024, 8, 1), date(2026, 2, 18)))
            assert len(results) > 0, f"No data for {series_id}"

    def test_corn_price_returns_observations(self) -> None:
        source = SeedFREDSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_series("PMAIZMTUSDM", date(2024, 8, 1), date(2026, 2, 18)))
        assert len(results) == 19  # Monthly from Aug 2024 to Feb 2026

    def test_feed_cost_correct_types(self) -> None:
        source = SeedFREDSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_series("PMAIZMTUSDM", date(2024, 8, 1), date(2024, 8, 31)))
        first = results[0]
        assert isinstance(first.value, Decimal)
        assert isinstance(first.observation_date, date)
        assert first.series_id == "PMAIZMTUSDM"

    def test_feed_cost_prices_positive(self) -> None:
        source = SeedFREDSource(data_dir=SEED_DIR)
        for series_id in ["PMAIZMTUSDM", "PSOYBUSDM", "PSMEAUSDM"]:
            results = run_async(source.fetch_series(series_id, date(2024, 8, 1), date(2026, 2, 18)))
            for obs in results:
                assert obs.value is not None and obs.value > 0, (
                    f"Non-positive price for {series_id} on {obs.observation_date}"
                )

    def test_treasury_series_still_work(self) -> None:
        """Verify existing treasury series are unaffected by multi-file change."""
        source = SeedFREDSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_series("DGS10", date(2024, 8, 1), date(2026, 2, 18)))
        assert len(results) > 0
        assert all(r.series_id == "DGS10" for r in results)
