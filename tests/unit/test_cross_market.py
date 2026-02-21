"""Unit tests for cross-market correlation analysis logic."""

import math
import statistics

import pytest


def pearson_correlation(x: list[float], y: list[float]) -> float:
    """Compute Pearson correlation coefficient between two sequences.

    Replicates the PostgreSQL CORR() aggregate in Python for testing.
    """
    if len(x) != len(y):
        raise ValueError("Sequences must have equal length")
    if len(x) < 2:
        raise ValueError("Need at least 2 observations")

    mean_x = statistics.mean(x)
    mean_y = statistics.mean(y)

    numerator = sum((xi - mean_x) * (yi - mean_y) for xi, yi in zip(x, y, strict=True))
    denom_x = math.sqrt(sum((xi - mean_x) ** 2 for xi in x))
    denom_y = math.sqrt(sum((yi - mean_y) ** 2 for yi in y))

    if denom_x == 0 or denom_y == 0:
        return 0.0

    return numerator / (denom_x * denom_y)


def select_optimal_lag(
    correlations: dict[int, float],
) -> tuple[int, float]:
    """Select the lag offset with the strongest absolute correlation.

    Returns (lag, correlation) tuple.
    """
    if not correlations:
        raise ValueError("No correlations provided")
    return max(correlations.items(), key=lambda item: abs(item[1]))


def compute_directional_bias(
    correlation: float,
    indicator_trend_pct: float,
    sample_size: int,
) -> str:
    """Determine directional bias from correlation and current trend.

    Replicates the SQL CASE logic from market_drivers.sql.
    """
    if abs(correlation) < 0.3:
        return "neutral"
    if sample_size < 6:
        return "neutral"
    if abs(indicator_trend_pct) < 0.5:
        return "neutral"
    if correlation * indicator_trend_pct > 0:
        return "bullish"
    if correlation * indicator_trend_pct < 0:
        return "bearish"
    return "neutral"


def classify_strength(correlation: float) -> str:
    """Classify correlation strength as strong, moderate or weak."""
    abs_corr = abs(correlation)
    if abs_corr >= 0.7:
        return "strong"
    if abs_corr >= 0.4:
        return "moderate"
    return "weak"


def classify_trend(indicator_trend_pct: float) -> str:
    """Classify trend as rising, falling or stable."""
    if indicator_trend_pct > 0.5:
        return "rising"
    if indicator_trend_pct < -0.5:
        return "falling"
    return "stable"


class TestPearsonCorrelation:
    """Tests for the Pearson correlation calculation."""

    def test_perfect_positive_correlation(self) -> None:
        x = [1.0, 2.0, 3.0, 4.0, 5.0]
        y = [2.0, 4.0, 6.0, 8.0, 10.0]
        assert pearson_correlation(x, y) == pytest.approx(1.0)

    def test_perfect_negative_correlation(self) -> None:
        x = [1.0, 2.0, 3.0, 4.0, 5.0]
        y = [10.0, 8.0, 6.0, 4.0, 2.0]
        assert pearson_correlation(x, y) == pytest.approx(-1.0)

    def test_zero_correlation(self) -> None:
        x = [1.0, 2.0, 3.0, 4.0, 5.0]
        y = [2.0, 4.0, 1.0, 5.0, 3.0]
        r = pearson_correlation(x, y)
        assert -1.0 <= r <= 1.0
        assert abs(r) < 0.5  # Should be near zero for uncorrelated data

    def test_correlation_in_range(self) -> None:
        x = [1.5, 2.3, 3.1, 4.7, 5.2, 6.8]
        y = [3.2, 4.1, 2.9, 5.5, 6.0, 7.1]
        r = pearson_correlation(x, y)
        assert -1.0 <= r <= 1.0

    def test_insufficient_data(self) -> None:
        with pytest.raises(ValueError, match="at least 2"):
            pearson_correlation([1.0], [2.0])

    def test_constant_series_returns_zero(self) -> None:
        x = [3.0, 3.0, 3.0, 3.0]
        y = [1.0, 2.0, 3.0, 4.0]
        assert pearson_correlation(x, y) == 0.0

    def test_mismatched_lengths_raises(self) -> None:
        with pytest.raises(ValueError, match="equal length"):
            pearson_correlation([1.0, 2.0], [1.0])


class TestOptimalLagSelection:
    """Tests for optimal lag offset selection."""

    def test_single_lag(self) -> None:
        lag, corr = select_optimal_lag({0: 0.65})
        assert lag == 0
        assert corr == 0.65

    def test_clear_winner(self) -> None:
        correlations = {0: 0.3, 1: 0.5, 2: 0.8, 3: 0.4, 4: 0.2}
        lag, corr = select_optimal_lag(correlations)
        assert lag == 2
        assert corr == 0.8

    def test_negative_winner(self) -> None:
        correlations = {0: 0.3, 1: -0.9, 2: 0.5}
        lag, corr = select_optimal_lag(correlations)
        assert lag == 1
        assert corr == -0.9

    def test_ties_resolved(self) -> None:
        correlations = {0: 0.5, 1: -0.5, 2: 0.3}
        lag, _ = select_optimal_lag(correlations)
        # Both 0 and 1 have abs(0.5), max() picks whichever comes first
        assert lag in (0, 1)

    def test_all_zero(self) -> None:
        correlations = {0: 0.0, 1: 0.0, 2: 0.0}
        lag, corr = select_optimal_lag(correlations)
        assert corr == 0.0

    def test_empty_raises(self) -> None:
        with pytest.raises(ValueError, match="No correlations"):
            select_optimal_lag({})


class TestDirectionalBias:
    """Tests for directional bias determination."""

    def test_rising_positive_is_bullish(self) -> None:
        assert compute_directional_bias(0.7, 3.0, 12) == "bullish"

    def test_falling_positive_is_bearish(self) -> None:
        assert compute_directional_bias(0.7, -3.0, 12) == "bearish"

    def test_rising_negative_is_bearish(self) -> None:
        assert compute_directional_bias(-0.7, 3.0, 12) == "bearish"

    def test_falling_negative_is_bullish(self) -> None:
        assert compute_directional_bias(-0.7, -3.0, 12) == "bullish"

    def test_weak_correlation_is_neutral(self) -> None:
        assert compute_directional_bias(0.2, 5.0, 12) == "neutral"

    def test_zero_trend_is_neutral(self) -> None:
        assert compute_directional_bias(0.8, 0.0, 12) == "neutral"

    def test_low_sample_is_neutral(self) -> None:
        assert compute_directional_bias(0.9, 5.0, 4) == "neutral"

    def test_small_trend_is_neutral(self) -> None:
        assert compute_directional_bias(0.8, 0.3, 12) == "neutral"


class TestIntelligenceSummary:
    """Tests for intelligence summary classification helpers."""

    def test_strong_classification(self) -> None:
        assert classify_strength(0.75) == "strong"
        assert classify_strength(-0.85) == "strong"

    def test_moderate_classification(self) -> None:
        assert classify_strength(0.5) == "moderate"
        assert classify_strength(-0.45) == "moderate"

    def test_weak_classification(self) -> None:
        assert classify_strength(0.2) == "weak"
        assert classify_strength(-0.1) == "weak"

    def test_boundary_strong(self) -> None:
        assert classify_strength(0.7) == "strong"

    def test_boundary_moderate(self) -> None:
        assert classify_strength(0.4) == "moderate"

    def test_rising_trend(self) -> None:
        assert classify_trend(3.5) == "rising"

    def test_falling_trend(self) -> None:
        assert classify_trend(-2.0) == "falling"

    def test_stable_trend(self) -> None:
        assert classify_trend(0.0) == "stable"
        assert classify_trend(0.3) == "stable"
        assert classify_trend(-0.4) == "stable"


class TestSignalCombination4Conditions:
    """Tests for the 4-condition signal combination scoring logic.

    The updated signal engine combines four conditions (curve shape,
    seasonal position, margin trend, market driver bias).
    """

    @staticmethod
    def _score(buy: int, wait: int, neutral: int) -> tuple[str, float]:
        """Replicate the 4-condition SQL signal combination logic."""
        total = buy + wait + neutral
        assert total == 4, f"Expected 4 conditions, got {total}"

        if buy == 4:
            return ("BUY", 0.95)
        if buy == 3 and neutral == 1:
            return ("BUY", 0.85)
        if buy == 3 and wait == 1:
            return ("BUY", 0.70)
        if buy == 2 and wait == 0:
            return ("BUY", 0.65)
        if wait == 4:
            return ("SELL", 0.95)
        if wait == 3 and neutral == 1:
            return ("SELL", 0.85)
        if wait == 3 and buy == 1:
            return ("SELL", 0.70)
        if wait == 2 and neutral == 2:
            return ("SELL", 0.60)
        if wait >= 2 and buy <= 1:
            return ("SELL", 0.55)
        return ("WAIT", 0.50)

    def test_four_buy_signals(self) -> None:
        direction, confidence = self._score(buy=4, wait=0, neutral=0)
        assert direction == "BUY"
        assert confidence == 0.95

    def test_three_buy_one_neutral(self) -> None:
        direction, confidence = self._score(buy=3, wait=0, neutral=1)
        assert direction == "BUY"
        assert confidence == 0.85

    def test_three_buy_one_wait(self) -> None:
        direction, confidence = self._score(buy=3, wait=1, neutral=0)
        assert direction == "BUY"
        assert confidence == 0.70

    def test_two_buy_two_neutral(self) -> None:
        direction, confidence = self._score(buy=2, wait=0, neutral=2)
        assert direction == "BUY"
        assert confidence == 0.65

    def test_four_wait_signals(self) -> None:
        direction, confidence = self._score(buy=0, wait=4, neutral=0)
        assert direction == "SELL"
        assert confidence == 0.95

    def test_three_wait_one_neutral(self) -> None:
        direction, confidence = self._score(buy=0, wait=3, neutral=1)
        assert direction == "SELL"
        assert confidence == 0.85

    def test_three_wait_one_buy(self) -> None:
        direction, confidence = self._score(buy=1, wait=3, neutral=0)
        assert direction == "SELL"
        assert confidence == 0.70

    def test_two_wait_two_neutral(self) -> None:
        direction, confidence = self._score(buy=0, wait=2, neutral=2)
        assert direction == "SELL"
        assert confidence == 0.60

    def test_two_wait_one_buy_one_neutral(self) -> None:
        direction, confidence = self._score(buy=1, wait=2, neutral=1)
        assert direction == "SELL"
        assert confidence == 0.55

    def test_mixed_equal(self) -> None:
        direction, confidence = self._score(buy=2, wait=2, neutral=0)
        assert direction == "WAIT"
        assert confidence == 0.50

    def test_all_neutral(self) -> None:
        direction, confidence = self._score(buy=0, wait=0, neutral=4)
        assert direction == "WAIT"
        assert confidence == 0.50
