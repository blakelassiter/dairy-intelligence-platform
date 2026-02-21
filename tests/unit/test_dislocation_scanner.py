"""Unit tests for dislocation scanner logic."""

from datetime import UTC
from decimal import Decimal

import pytest


class TestZScoreCalculation:
    """Tests for z-score computation from spread data."""

    @staticmethod
    def _z_score(current: float, mean: float, std: float) -> float:
        """Replicate the SQL z-score calculation."""
        if std <= 0:
            return 0.0
        return (current - mean) / std

    def test_positive_z_score(self) -> None:
        z = self._z_score(current=2.0, mean=1.0, std=0.5)
        assert z == pytest.approx(2.0)

    def test_negative_z_score(self) -> None:
        z = self._z_score(current=0.5, mean=1.5, std=0.5)
        assert z == pytest.approx(-2.0)

    def test_zero_std_returns_zero(self) -> None:
        z = self._z_score(current=1.0, mean=1.0, std=0.0)
        assert z == 0.0

    def test_at_mean_returns_zero(self) -> None:
        z = self._z_score(current=1.45, mean=1.45, std=0.3)
        assert z == pytest.approx(0.0)

    def test_one_std_above(self) -> None:
        z = self._z_score(current=1.75, mean=1.45, std=0.3)
        assert z == pytest.approx(1.0)


class TestDislocationThreshold:
    """Tests for dislocation detection threshold."""

    @staticmethod
    def _is_dislocation(z_score: float, threshold: float = 2.0) -> bool:
        """A dislocation exists when |z-score| > threshold."""
        return abs(z_score) > threshold

    def test_z_1_5_not_dislocation(self) -> None:
        assert not self._is_dislocation(1.5)

    def test_z_2_0_not_dislocation(self) -> None:
        """Exactly 2.0 is not a dislocation (> not >=)."""
        assert not self._is_dislocation(2.0)

    def test_z_2_5_is_dislocation(self) -> None:
        assert self._is_dislocation(2.5)

    def test_negative_z_2_5_is_dislocation(self) -> None:
        assert self._is_dislocation(-2.5)

    def test_z_3_0_is_dislocation(self) -> None:
        assert self._is_dislocation(3.0)


class TestDollarValueEstimation:
    """Tests for estimated dollar value of a dislocation."""

    @staticmethod
    def _estimate_value(current_spread: float, historical_avg: float, contract_size: int) -> float:
        """Dollar value = |current - avg| * contract_size."""
        return abs(current_spread - historical_avg) * contract_size

    def test_cheese_to_milk_value(self) -> None:
        # Spread is $0.63 below average, cheese contract = 20,000 lbs
        value = self._estimate_value(
            current_spread=0.82,
            historical_avg=1.45,
            contract_size=20000,
        )
        assert value == pytest.approx(12600.0)

    def test_zero_deviation_zero_value(self) -> None:
        value = self._estimate_value(
            current_spread=1.45,
            historical_avg=1.45,
            contract_size=20000,
        )
        assert value == pytest.approx(0.0)

    def test_positive_deviation(self) -> None:
        value = self._estimate_value(
            current_spread=2.00,
            historical_avg=1.50,
            contract_size=44000,
        )
        assert value == pytest.approx(22000.0)


class TestSuggestedAction:
    """Tests for suggested action text generation."""

    @staticmethod
    def _action(
        spread_name: str,
        instrument_a: str,
        instrument_b: str,
        z_score: float,
    ) -> str:
        """Generate action text based on spread direction."""
        if z_score > 2:
            return (
                f"{spread_name} spread is {round(z_score, 1)} std devs "
                f"above 60-day average. Consider reducing {instrument_a} "
                f"exposure relative to {instrument_b}."
            )
        if z_score < -2:
            return (
                f"{spread_name} spread is {round(abs(z_score), 1)} std devs "
                f"below 60-day average. Consider increasing {instrument_a} "
                f"allocation relative to {instrument_b}."
            )
        return ""

    def test_above_average_suggests_reducing(self) -> None:
        action = self._action("Cheese-to-Milk", "CSC", "DC", 2.5)
        assert "reducing" in action
        assert "CSC" in action

    def test_below_average_suggests_increasing(self) -> None:
        action = self._action("Cheese-to-Milk", "CSC", "DC", -2.3)
        assert "increasing" in action
        assert "CSC" in action

    def test_within_range_returns_empty(self) -> None:
        action = self._action("Cheese-to-Milk", "CSC", "DC", 1.0)
        assert action == ""

    def test_action_includes_spread_name(self) -> None:
        action = self._action("Block-to-Barrel", "BLK", "CSC", 3.0)
        assert "Block-to-Barrel" in action

    def test_action_includes_z_score(self) -> None:
        action = self._action("Cheese-to-Whey", "CSC", "DY", 2.8)
        assert "2.8" in action


class TestSpreadPairs:
    """Tests for the defined spread pair relationships."""

    MONITORED_SPREADS = [
        ("Cheese-to-Milk", "CSC", "DC"),
        ("Butter-to-Milk", "CB", "GDK"),
        ("Block-to-Barrel", "BLK", "CSC"),
        ("Cheese-to-Whey", "CSC", "DY"),
        ("Class III-to-IV", "DC", "GDK"),
    ]

    def test_five_spread_pairs_defined(self) -> None:
        assert len(self.MONITORED_SPREADS) == 5

    def test_all_instruments_are_dairy(self) -> None:
        dairy_symbols = {"DC", "GDK", "CSC", "BLK", "CB", "DY"}
        for _, a, b in self.MONITORED_SPREADS:
            assert a in dairy_symbols, f"{a} not in dairy symbols"
            assert b in dairy_symbols, f"{b} not in dairy symbols"

    def test_spread_names_unique(self) -> None:
        names = [s[0] for s in self.MONITORED_SPREADS]
        assert len(names) == len(set(names))


class TestDislocationPydanticModel:
    """Test the Dislocation Pydantic model."""

    def test_model_construction(self) -> None:
        from datetime import date, datetime

        from src.models.pydantic.signals import Dislocation

        d = Dislocation(
            dislocation_id="abc123",
            detection_date=date(2025, 10, 15),
            instrument_a="CSC",
            instrument_b="DC",
            spread_name="Cheese-to-Milk",
            current_spread=Decimal("0.82"),
            historical_avg_spread=Decimal("1.45"),
            historical_std=Decimal("0.27"),
            z_score=Decimal("-2.33"),
            estimated_value_per_unit=Decimal("12600.00"),
            suggested_action="Increase cheese production allocation",
            expires_at=datetime(2025, 10, 17, tzinfo=UTC),
        )
        assert d.instrument_a == "CSC"
        assert d.z_score < 0
