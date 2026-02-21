"""Property-based and unit tests for the forward curve construction."""

import math
from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from src.curves.engine import MIN_KNOT_POINTS, construct_forward_curve


def _make_contract_months(as_of: date, count: int) -> list[date]:
    """Generate consecutive monthly contract dates starting from as_of."""
    months = []
    current = date(as_of.year, as_of.month, 1) + timedelta(days=32)
    current = date(current.year, current.month, 1)
    for _ in range(count):
        months.append(current)
        next_m = current.month + 1
        next_y = current.year
        if next_m > 12:
            next_m = 1
            next_y += 1
        current = date(next_y, next_m, 1)
    return months


AS_OF = date(2025, 10, 15)


@given(
    prices=st.lists(
        st.decimals(min_value=1, max_value=50, places=2, allow_nan=False, allow_infinity=False),
        min_size=3,
        max_size=24,
    )
)
@settings(max_examples=50)
def test_curve_output_has_no_nans(prices: list[Decimal]) -> None:
    """Interpolated curve should never contain NaN values."""
    months = _make_contract_months(AS_OF, len(prices))
    points = construct_forward_curve(months, prices, AS_OF)
    for point in points:
        assert not math.isnan(float(point.interpolated_price)), f"NaN found at {point.curve_date}"


@given(
    prices=st.lists(
        st.decimals(min_value=1, max_value=50, places=2, allow_nan=False, allow_infinity=False),
        min_size=3,
        max_size=24,
    )
)
@settings(max_examples=50)
def test_curve_is_continuous(prices: list[Decimal]) -> None:
    """Adjacent curve points should not have unreasonable jumps.

    The max jump between adjacent daily points should be less than
    the total range of the input prices.
    """
    months = _make_contract_months(AS_OF, len(prices))
    points = construct_forward_curve(months, prices, AS_OF)

    if len(points) < 2:
        return

    price_range = float(max(prices) - min(prices)) + 1.0  # +1 for safety margin

    for i in range(1, len(points)):
        diff = abs(float(points[i].interpolated_price) - float(points[i - 1].interpolated_price))
        assert diff < price_range, (
            f"Jump of {diff} between {points[i - 1].curve_date} and {points[i].curve_date} "
            f"exceeds price range {price_range}"
        )


def test_curve_preserves_knot_points() -> None:
    """Interpolated curve should pass through the original settlement prices."""
    months = _make_contract_months(AS_OF, 6)
    prices = [
        Decimal("18.50"),
        Decimal("19.00"),
        Decimal("19.50"),
        Decimal("19.80"),
        Decimal("19.60"),
        Decimal("19.30"),
    ]

    points = construct_forward_curve(months, prices, AS_OF)

    knot_points = [p for p in points if p.is_knot_point]
    assert len(knot_points) == 6

    for knot, expected_price in zip(knot_points, prices, strict=True):
        assert knot.interpolated_price == expected_price, (
            f"Knot point at {knot.curve_date}: expected {expected_price}, "
            f"got {knot.interpolated_price}"
        )


def test_decimal_precision_round_trip() -> None:
    """Decimal -> float64 -> Decimal round-trip preserves 6 decimal places."""
    months = _make_contract_months(AS_OF, 4)
    prices = [
        Decimal("18.123456"),
        Decimal("19.654321"),
        Decimal("20.111111"),
        Decimal("19.999999"),
    ]

    points = construct_forward_curve(months, prices, AS_OF)

    for point in points:
        # Verify all prices have at most 6 decimal places
        price_str = str(point.interpolated_price)
        if "." in price_str:
            decimal_places = len(price_str.split(".")[1])
            assert decimal_places <= 6, (
                f"Price {point.interpolated_price} has {decimal_places} decimal places"
            )


def test_pchip_produces_valid_curve() -> None:
    """PCHIP interpolation produces same schema as cubic spline."""
    months = _make_contract_months(AS_OF, 6)
    prices = [
        Decimal("18.50"),
        Decimal("19.00"),
        Decimal("19.50"),
        Decimal("19.80"),
        Decimal("19.60"),
        Decimal("19.30"),
    ]

    cubic_points = construct_forward_curve(months, prices, AS_OF, method="cubic_spline")
    pchip_points = construct_forward_curve(months, prices, AS_OF, method="pchip")

    # Same number of points (same date range)
    assert len(cubic_points) == len(pchip_points)

    # Same dates
    for c, p in zip(cubic_points, pchip_points, strict=True):
        assert c.curve_date == p.curve_date
        assert c.days_to_delivery == p.days_to_delivery
        assert c.is_knot_point == p.is_knot_point

    # Knot points should be identical
    cubic_knots = [p for p in cubic_points if p.is_knot_point]
    pchip_knots = [p for p in pchip_points if p.is_knot_point]
    for c, p in zip(cubic_knots, pchip_knots, strict=True):
        assert c.interpolated_price == p.interpolated_price


def test_minimum_points_required() -> None:
    """Fewer than 3 settlement points should raise ValueError."""
    months = _make_contract_months(AS_OF, 2)
    prices = [Decimal("18.50"), Decimal("19.00")]

    with pytest.raises(ValueError, match=f"at least {MIN_KNOT_POINTS}"):
        construct_forward_curve(months, prices, AS_OF)


def test_mismatched_lengths_raises() -> None:
    """Different length inputs should raise ValueError."""
    months = _make_contract_months(AS_OF, 3)
    prices = [Decimal("18.50"), Decimal("19.00")]

    with pytest.raises(ValueError, match="same length"):
        construct_forward_curve(months, prices, AS_OF)


def test_curve_dates_are_chronological() -> None:
    """All curve points should be in chronological order."""
    months = _make_contract_months(AS_OF, 6)
    prices = [
        Decimal("18.50"),
        Decimal("19.00"),
        Decimal("19.50"),
        Decimal("19.80"),
        Decimal("19.60"),
        Decimal("19.30"),
    ]

    points = construct_forward_curve(months, prices, AS_OF)

    for i in range(1, len(points)):
        assert points[i].curve_date > points[i - 1].curve_date
