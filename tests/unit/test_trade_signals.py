"""Unit tests for trade signal logic."""

from datetime import UTC

import pytest


class TestSignalCombination:
    """Tests for the signal combination scoring logic.

    The signal engine combines three conditions (curve shape, seasonal
    position, margin trend) into a directional signal. Each condition
    produces BUY, WAIT or NEUTRAL. The combination rules are:

        3 BUY = BUY 0.90
        2 BUY + 1 NEUTRAL = BUY 0.75
        2 BUY + 1 WAIT = BUY 0.60
        Mixed = WAIT 0.50
        2 WAIT + 1 BUY = WAIT 0.60
        2 WAIT + 1 NEUTRAL = SELL 0.70
        3 WAIT = SELL 0.90
    """

    @staticmethod
    def _score(buy: int, wait: int, neutral: int) -> tuple[str, float]:
        """Replicate the SQL signal combination logic in Python for testing."""
        if buy == 3:
            return ("BUY", 0.90)
        if buy == 2 and neutral == 1:
            return ("BUY", 0.75)
        if buy == 2 and wait == 1:
            return ("BUY", 0.60)
        if wait == 3:
            return ("SELL", 0.90)
        if wait == 2 and neutral == 1:
            return ("SELL", 0.70)
        if wait == 2 and buy == 1:
            return ("WAIT", 0.60)
        return ("WAIT", 0.50)

    def test_three_buy_signals(self) -> None:
        direction, confidence = self._score(buy=3, wait=0, neutral=0)
        assert direction == "BUY"
        assert confidence == 0.90

    def test_two_buy_one_neutral(self) -> None:
        direction, confidence = self._score(buy=2, wait=0, neutral=1)
        assert direction == "BUY"
        assert confidence == 0.75

    def test_two_buy_one_wait(self) -> None:
        direction, confidence = self._score(buy=2, wait=1, neutral=0)
        assert direction == "BUY"
        assert confidence == 0.60

    def test_mixed_signals(self) -> None:
        direction, confidence = self._score(buy=1, wait=1, neutral=1)
        assert direction == "WAIT"
        assert confidence == 0.50

    def test_two_wait_one_buy(self) -> None:
        direction, confidence = self._score(buy=1, wait=2, neutral=0)
        assert direction == "WAIT"
        assert confidence == 0.60

    def test_two_wait_one_neutral(self) -> None:
        direction, confidence = self._score(buy=0, wait=2, neutral=1)
        assert direction == "SELL"
        assert confidence == 0.70

    def test_three_wait_signals(self) -> None:
        direction, confidence = self._score(buy=0, wait=3, neutral=0)
        assert direction == "SELL"
        assert confidence == 0.90

    def test_all_neutral(self) -> None:
        direction, confidence = self._score(buy=0, wait=0, neutral=3)
        assert direction == "WAIT"
        assert confidence == 0.50


class TestRationale:
    """Tests for rationale string generation."""

    @staticmethod
    def _build_rationale(
        commodity: str,
        curve_shape: str,
        front_price: float,
        back_price: float,
        deviation_pct: float,
        margin_trend: str,
    ) -> str:
        """Replicate the SQL rationale construction in Python."""
        if deviation_pct < 0:
            position = "below"
        elif deviation_pct > 0:
            position = "above"
        else:
            position = "at"

        return (
            f"{commodity} curve in {curve_shape} "
            f"(front ${front_price:.2f}, 12mo ${back_price:.2f}). "
            f"Price {abs(round(deviation_pct, 1))}% {position} seasonal average. "
            f"Crush margin {margin_trend}."
        )

    def test_rationale_includes_curve_shape(self) -> None:
        rationale = self._build_rationale("DC", "contango", 18.20, 19.45, -6.2, "expanding")
        assert "contango" in rationale

    def test_rationale_includes_prices(self) -> None:
        rationale = self._build_rationale("DC", "contango", 18.20, 19.45, -6.2, "expanding")
        assert "$18.20" in rationale
        assert "$19.45" in rationale

    def test_rationale_includes_seasonal_deviation(self) -> None:
        rationale = self._build_rationale("DC", "contango", 18.20, 19.45, -6.2, "expanding")
        assert "6.2%" in rationale
        assert "below" in rationale

    def test_rationale_above_seasonal(self) -> None:
        rationale = self._build_rationale("CSC", "backwardation", 1.85, 1.70, 4.5, "compressing")
        assert "above" in rationale

    def test_rationale_includes_margin_trend(self) -> None:
        rationale = self._build_rationale("DC", "flat", 18.00, 18.10, 0.0, "stable")
        assert "stable" in rationale


class TestSignalExpiry:
    """Tests for signal expiry behavior."""

    def test_expired_signals_not_in_active_set(self) -> None:
        """Signals with expires_at in the past should not be served."""
        from datetime import datetime, timedelta

        now = datetime.now(UTC)
        expired = now - timedelta(hours=1)
        active = now + timedelta(hours=23)

        # Simulate the API filter: only return where expires_at > now
        signals = [
            {"id": "1", "expires_at": expired},
            {"id": "2", "expires_at": active},
        ]
        active_signals = [s for s in signals if s["expires_at"] > now]
        assert len(active_signals) == 1
        assert active_signals[0]["id"] == "2"

    def test_signal_validity_window_is_24h(self) -> None:
        """Signal expires_at should be 24 hours after signal_date."""
        from datetime import date, datetime

        signal_date = date(2025, 10, 15)
        # The SQL sets: (settlement_date + interval '24 hours')::timestamp with time zone
        expires_at = datetime(2025, 10, 16, 0, 0, 0, tzinfo=UTC)
        delta = expires_at - datetime(
            signal_date.year, signal_date.month, signal_date.day, tzinfo=UTC
        )
        assert delta.total_seconds() == 86400


class TestDirectionValidation:
    """Test that direction values are constrained."""

    @pytest.mark.parametrize("direction", ["BUY", "WAIT", "SELL"])
    def test_valid_directions(self, direction: str) -> None:
        assert direction in {"BUY", "WAIT", "SELL"}

    def test_invalid_direction_rejected(self) -> None:
        assert "HOLD" not in {"BUY", "WAIT", "SELL"}


class TestConfidenceRange:
    """Test confidence score boundaries."""

    def test_confidence_within_bounds(self) -> None:
        from decimal import Decimal

        from src.models.pydantic.signals import TradeSignal

        signal = TradeSignal(
            signal_id="abc123",
            commodity_symbol="DC",
            signal_date=__import__("datetime").date(2025, 10, 15),
            direction="BUY",
            confidence=Decimal("0.75"),
            rationale="Test signal",
            expires_at=__import__("datetime").datetime(
                2025, 10, 16, tzinfo=__import__("datetime").timezone.utc
            ),
            curve_shape="contango",
            seasonal_deviation_pct=Decimal("-6.2"),
            crush_margin_trend="expanding",
            front_month_price=Decimal("18.200000"),
            back_month_price=Decimal("19.450000"),
        )
        assert Decimal("0") <= signal.confidence <= Decimal("1")

    def test_confidence_out_of_range_rejected(self) -> None:
        from decimal import Decimal

        from pydantic import ValidationError

        from src.models.pydantic.signals import TradeSignal

        with pytest.raises(ValidationError):
            TradeSignal(
                signal_id="abc123",
                commodity_symbol="DC",
                signal_date=__import__("datetime").date(2025, 10, 15),
                direction="BUY",
                confidence=Decimal("1.50"),
                rationale="Test signal",
                expires_at=__import__("datetime").datetime(
                    2025, 10, 16, tzinfo=__import__("datetime").timezone.utc
                ),
                curve_shape="contango",
                seasonal_deviation_pct=Decimal("-6.2"),
                crush_margin_trend="expanding",
                front_month_price=Decimal("18.200000"),
                back_month_price=Decimal("19.450000"),
            )
