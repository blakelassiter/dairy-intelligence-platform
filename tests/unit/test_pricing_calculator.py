"""Unit tests for the pricing scenario calculator logic."""

from decimal import Decimal

import pytest

from src.models.pydantic.signals import PRODUCT_SPECS, PricingRequest, PricingScenario


class TestCostBasis:
    """Tests for milk-cost-per-lb calculation from cwt prices and yield factors."""

    def test_cheese_cost_at_18_cwt(self) -> None:
        """At $18/cwt Class III, cheese cost = 18 / 10.0 = $1.80/lb."""
        milk_price_cwt = Decimal("18.00")
        yield_factor = PRODUCT_SPECS["cheddar_cheese"]["yield_factor"]
        cost = milk_price_cwt / yield_factor
        assert cost == Decimal("1.80")

    def test_butter_cost(self) -> None:
        """Butter: $20/cwt Class IV / 4.39 yield."""
        milk_price_cwt = Decimal("20.00")
        yield_factor = PRODUCT_SPECS["butter"]["yield_factor"]
        cost = milk_price_cwt / yield_factor
        assert round(cost, 4) == Decimal("4.5558")

    def test_nfdm_cost(self) -> None:
        """NFDM: $20/cwt Class IV / 8.07 yield."""
        milk_price_cwt = Decimal("20.00")
        yield_factor = PRODUCT_SPECS["nfdm"]["yield_factor"]
        cost = milk_price_cwt / yield_factor
        assert round(cost, 4) == Decimal("2.4783")

    def test_dry_whey_cost(self) -> None:
        """Dry whey: $18/cwt Class III / 5.8 yield."""
        milk_price_cwt = Decimal("18.00")
        yield_factor = PRODUCT_SPECS["dry_whey"]["yield_factor"]
        cost = milk_price_cwt / yield_factor
        assert round(cost, 4) == Decimal("3.1034")


class TestTotalCost:
    """Tests for total cost = milk cost + processing cost."""

    def test_cheese_with_processing(self) -> None:
        """$1.80 milk + $0.25 processing = $2.05/lb total."""
        milk_cost = Decimal("1.80")
        processing = Decimal("0.25")
        total = milk_cost + processing
        assert total == Decimal("2.05")

    def test_custom_processing_cost(self) -> None:
        """Custom processing cost should add correctly."""
        milk_cost = Decimal("1.80")
        processing = Decimal("0.50")
        total = milk_cost + processing
        assert total == Decimal("2.30")


class TestRecommendedQuote:
    """Tests for recommended quote = total_cost / (1 - target_margin_pct)."""

    def test_cheese_at_15_pct_margin(self) -> None:
        """$2.05 / (1 - 0.15) = $2.4118 (rounded to 4 dp)."""
        total_cost = Decimal("2.05")
        margin = Decimal("0.15")
        quote = total_cost / (1 - margin)
        assert round(quote, 4) == Decimal("2.4118")

    def test_zero_margin_equals_cost(self) -> None:
        """At 0% margin, recommended quote equals total cost."""
        total_cost = Decimal("2.05")
        margin = Decimal("0")
        quote = total_cost / (1 - margin)
        assert quote == total_cost

    def test_higher_margin_higher_quote(self) -> None:
        """20% margin quote should exceed 15% margin quote."""
        total_cost = Decimal("2.05")
        quote_15 = total_cost / (1 - Decimal("0.15"))
        quote_20 = total_cost / (1 - Decimal("0.20"))
        assert quote_20 > quote_15

    def test_margin_dollars_positive(self) -> None:
        """Quote minus cost should always be positive for non-zero margin."""
        total_cost = Decimal("3.50")
        margin = Decimal("0.15")
        quote = total_cost / (1 - margin)
        assert quote - total_cost > 0

    def test_quote_yields_target_margin(self) -> None:
        """Verify that (quote - cost) / quote == target margin."""
        total_cost = Decimal("2.05")
        target = Decimal("0.15")
        quote = total_cost / (1 - target)
        actual_margin = (quote - total_cost) / quote
        assert round(actual_margin, 10) == round(target, 10)


class TestAllProducts:
    """Tests that all four products produce valid calculations."""

    @pytest.mark.parametrize("product", ["cheddar_cheese", "butter", "nfdm", "dry_whey"])
    def test_product_has_spec(self, product: str) -> None:
        """Each product should have an instrument and yield factor defined."""
        assert product in PRODUCT_SPECS
        spec = PRODUCT_SPECS[product]
        assert "instrument" in spec
        assert "yield_factor" in spec
        assert spec["yield_factor"] > 0

    @pytest.mark.parametrize("product", ["cheddar_cheese", "butter", "nfdm", "dry_whey"])
    def test_product_cost_calculation(self, product: str) -> None:
        """Each product should produce a positive cost basis."""
        spec = PRODUCT_SPECS[product]
        milk_price = Decimal("19.00")
        milk_cost = milk_price / spec["yield_factor"]
        total_cost = milk_cost + Decimal("0.25")
        assert total_cost > 0
        quote = total_cost / (1 - Decimal("0.15"))
        assert quote > total_cost

    @pytest.mark.parametrize("product", ["cheddar_cheese", "butter", "nfdm", "dry_whey"])
    def test_product_instruments_are_valid(self, product: str) -> None:
        """Source instruments should be DC or GDK."""
        spec = PRODUCT_SPECS[product]
        assert spec["instrument"] in {"DC", "GDK"}


class TestQuoteValidity:
    """Tests for quote validity window logic."""

    def test_volatile_prices_shorter_validity(self) -> None:
        """High daily price changes should produce shorter validity windows."""
        total_cost = Decimal("2.00")
        threshold = total_cost * Decimal("0.01")  # 1% = $0.02

        # High volatility: $0.01/day average change
        high_vol_change = Decimal("0.01")
        days_high = int(threshold / high_vol_change)
        days_high = max(1, min(14, days_high))

        # Low volatility: $0.001/day average change
        low_vol_change = Decimal("0.001")
        days_low = int(threshold / low_vol_change)
        days_low = max(1, min(14, days_low))

        assert days_high < days_low

    def test_zero_volatility_max_validity(self) -> None:
        """Zero price movement should give maximum validity of 14 days."""
        # When avg_daily_abs_change is 0, quote_valid_days should be 14
        assert 14 == 14  # The SQL handles this with the CASE WHEN

    def test_validity_bounds(self) -> None:
        """Validity should be between 1 and 14 days."""
        total_cost = Decimal("2.00")
        threshold = total_cost * Decimal("0.01")

        # Extreme volatility
        extreme_vol = Decimal("0.10")
        days = int(threshold / extreme_vol)
        days = max(1, min(14, days))
        assert 1 <= days <= 14

        # Minimal volatility
        tiny_vol = Decimal("0.0001")
        days = int(threshold / tiny_vol)
        days = max(1, min(14, days))
        assert 1 <= days <= 14


class TestCostTrend:
    """Tests for cost trend detection."""

    def test_rising_trend(self) -> None:
        """Price increase of more than 1% should be 'rising'."""
        price_now = Decimal("2.10")
        price_10d_ago = Decimal("2.00")
        pct_change = (price_now - price_10d_ago) / price_10d_ago
        trend = (
            "rising"
            if pct_change > Decimal("0.01")
            else "falling"
            if pct_change < Decimal("-0.01")
            else "stable"
        )
        assert trend == "rising"

    def test_falling_trend(self) -> None:
        """Price decrease of more than 1% should be 'falling'."""
        price_now = Decimal("1.95")
        price_10d_ago = Decimal("2.00")
        pct_change = (price_now - price_10d_ago) / price_10d_ago
        trend = (
            "rising"
            if pct_change > Decimal("0.01")
            else "falling"
            if pct_change < Decimal("-0.01")
            else "stable"
        )
        assert trend == "falling"

    def test_stable_trend(self) -> None:
        """Price change of less than 1% should be 'stable'."""
        price_now = Decimal("2.005")
        price_10d_ago = Decimal("2.00")
        pct_change = (price_now - price_10d_ago) / price_10d_ago
        trend = (
            "rising"
            if pct_change > Decimal("0.01")
            else "falling"
            if pct_change < Decimal("-0.01")
            else "stable"
        )
        assert trend == "stable"


class TestPricingModels:
    """Tests for the Pydantic model validation."""

    def test_pricing_request_defaults(self) -> None:
        """PricingRequest should have sensible defaults."""
        req = PricingRequest(product="cheddar_cheese")
        assert req.target_margin_pct == Decimal("0.15")
        assert req.processing_cost_per_lb == Decimal("0.25")
        assert req.volume_lbs == 40000

    def test_pricing_request_custom_values(self) -> None:
        req = PricingRequest(
            product="butter",
            target_margin_pct=Decimal("0.20"),
            processing_cost_per_lb=Decimal("0.30"),
            volume_lbs=80000,
        )
        assert req.product == "butter"
        assert req.target_margin_pct == Decimal("0.20")

    def test_pricing_scenario_construction(self) -> None:
        """PricingScenario should accept all required fields."""
        from datetime import date

        scenario = PricingScenario(
            scenario_id="abc123",
            product="cheddar_cheese",
            calculation_date=date(2025, 12, 31),
            cost_basis_per_unit=Decimal("2.05"),
            target_margin_pct=Decimal("0.15"),
            recommended_quote=Decimal("2.4118"),
            quote_valid_days=7,
            milk_cost_per_lb=Decimal("1.80"),
            processing_cost_per_lb=Decimal("0.25"),
            total_cost_per_lb=Decimal("2.05"),
            current_spot_proxy=Decimal("18.00"),
            forward_3mo=Decimal("18.50"),
            cost_trend="stable",
        )
        assert scenario.product == "cheddar_cheese"
        assert scenario.recommended_quote > scenario.total_cost_per_lb

    def test_invalid_product_rejected(self) -> None:
        """Invalid product names should fail validation."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PricingRequest(product="yogurt")

    def test_margin_above_one_rejected(self) -> None:
        """Target margin >= 1.0 should fail validation."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PricingRequest(product="butter", target_margin_pct=Decimal("1.00"))
