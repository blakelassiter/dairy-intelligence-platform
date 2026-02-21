"""Unit tests for crush margin calculations with hand-calculated examples."""

from decimal import Decimal

# USDA standard yields
CHEESE_YIELD = Decimal("10.0")
WHEY_YIELD = Decimal("5.8")


def _calculate_crush_margin(
    milk_price_cwt: Decimal,
    cheese_price_lb: Decimal,
    whey_price_lb: Decimal,
) -> Decimal:
    """Replicate the crush margin formula used in the dbt model."""
    return (cheese_price_lb * CHEESE_YIELD + whey_price_lb * WHEY_YIELD) - milk_price_cwt


def test_crush_margin_calculation() -> None:
    """At P_milk=$18/cwt, P_cheese=$1.80/lb, P_whey=$0.45/lb:
    Margin = (1.80 * 10.0 + 0.45 * 5.8) - 18.00
           = (18.00 + 2.61) - 18.00
           = 2.61
    """
    margin = _calculate_crush_margin(
        milk_price_cwt=Decimal("18.00"),
        cheese_price_lb=Decimal("1.80"),
        whey_price_lb=Decimal("0.45"),
    )
    assert margin == Decimal("2.61")


def test_crush_margin_negative() -> None:
    """When milk is expensive relative to products, margin goes negative."""
    margin = _calculate_crush_margin(
        milk_price_cwt=Decimal("25.00"),
        cheese_price_lb=Decimal("1.50"),
        whey_price_lb=Decimal("0.30"),
    )
    # (1.50 * 10.0 + 0.30 * 5.8) - 25.00 = (15.00 + 1.74) - 25.00 = -8.26
    assert margin == Decimal("-8.26")
    assert margin < 0


def test_crush_margin_components_sum() -> None:
    """Cheese value + whey value - milk cost = margin, always."""
    test_cases = [
        (Decimal("18.00"), Decimal("1.80"), Decimal("0.45")),
        (Decimal("20.00"), Decimal("2.00"), Decimal("0.50")),
        (Decimal("16.00"), Decimal("1.60"), Decimal("0.35")),
        (Decimal("22.50"), Decimal("1.90"), Decimal("0.55")),
    ]

    for milk, cheese, whey in test_cases:
        margin = _calculate_crush_margin(milk, cheese, whey)
        cheese_value = cheese * CHEESE_YIELD
        whey_value = whey * WHEY_YIELD
        expected = cheese_value + whey_value - milk
        assert margin == expected, (
            f"Margin mismatch: {margin} != {expected} for milk={milk}, cheese={cheese}, whey={whey}"
        )


def test_crush_margin_zero() -> None:
    """Margin is exactly zero when product value equals milk cost."""
    # Solve: cheese * 10 + whey * 5.8 = milk
    # 2.00 * 10 + 0.00 * 5.8 = 20.00
    margin = _calculate_crush_margin(
        milk_price_cwt=Decimal("20.00"),
        cheese_price_lb=Decimal("2.00"),
        whey_price_lb=Decimal("0.00"),
    )
    assert margin == Decimal("0.00")


def test_crush_margin_typical_range() -> None:
    """Typical dairy crush margins should be in a reasonable range ($-5 to $10)."""
    margin = _calculate_crush_margin(
        milk_price_cwt=Decimal("19.00"),
        cheese_price_lb=Decimal("1.85"),
        whey_price_lb=Decimal("0.42"),
    )
    # (1.85 * 10.0 + 0.42 * 5.8) - 19.00 = (18.50 + 2.436) - 19.00 = 1.936
    assert Decimal("-5.00") < margin < Decimal("10.00")
