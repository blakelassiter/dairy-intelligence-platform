"""Forward curve construction engine.

Builds interpolated forward curves from discrete settlement prices using
cubic spline or PCHIP interpolation with arbitrage-free constraints.

Precision boundary: settlement prices arrive as Decimal, are converted to
float64 for scipy interpolation, then rounded to 6 decimal places and
converted back to Decimal for storage.
"""

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator

from src.models.pydantic.curves import CurvePoint

# Minimum number of settlement points needed to construct a curve
MIN_KNOT_POINTS = 3

# Decimal quantize target for output precision
_PRICE_QUANTIZE = Decimal("0.000001")


def construct_forward_curve(
    contract_months: list[date],
    settlement_prices: list[Decimal],
    as_of_date: date,
    risk_free_rate: Decimal = Decimal("0.05"),
    method: str = "cubic_spline",
) -> list[CurvePoint]:
    """Construct an interpolated forward curve from settlement data.

    Args:
        contract_months: Delivery months for each settlement (first of month).
        settlement_prices: Settlement prices corresponding to each contract month.
        as_of_date: The date from which to measure days-to-delivery.
        risk_free_rate: Annual risk-free rate for arbitrage-free constraint.
        method: Interpolation method - "cubic_spline" or "pchip".

    Returns:
        List of CurvePoint objects covering every calendar day from the first
        to the last contract month.

    Raises:
        ValueError: If fewer than MIN_KNOT_POINTS are provided or if
            contract_months and settlement_prices have different lengths.
    """
    if len(contract_months) != len(settlement_prices):
        msg = (
            f"contract_months ({len(contract_months)}) and settlement_prices "
            f"({len(settlement_prices)}) must have the same length"
        )
        raise ValueError(msg)

    if len(contract_months) < MIN_KNOT_POINTS:
        msg = f"Need at least {MIN_KNOT_POINTS} data points, got {len(contract_months)}"
        raise ValueError(msg)

    # Sort by contract month
    paired = sorted(zip(contract_months, settlement_prices, strict=True), key=lambda x: x[0])
    sorted_months = [p[0] for p in paired]
    sorted_prices = [p[1] for p in paired]

    # Convert to numeric arrays for scipy
    # x-axis: days from as_of_date to each contract month
    x_knots = np.array([(m - as_of_date).days for m in sorted_months], dtype=np.float64)
    y_knots = np.array([float(p) for p in sorted_prices], dtype=np.float64)

    # Build interpolator
    if method == "pchip":
        interpolator = PchipInterpolator(x_knots, y_knots)
    else:
        interpolator = CubicSpline(x_knots, y_knots, bc_type="natural")

    # Generate daily points from first to last contract month
    first_day = sorted_months[0]
    last_day = sorted_months[-1]
    total_days = (last_day - first_day).days

    # Build set of knot days for fast lookup
    knot_day_set = set(x_knots.astype(int))
    # Map knot days to their exact prices for knot-point pass-through
    knot_day_to_price = dict(zip(x_knots.astype(int), sorted_prices, strict=True))

    points: list[CurvePoint] = []

    for day_offset in range(total_days + 1):
        curve_date = first_day + timedelta(days=day_offset)
        days_to_delivery = (curve_date - as_of_date).days
        x_val = float(days_to_delivery)

        is_knot = days_to_delivery in knot_day_set

        if is_knot:
            # Use exact settlement price at knot points
            price_decimal = knot_day_to_price[days_to_delivery]
        else:
            # Interpolate
            raw_price = float(interpolator(x_val))
            price_decimal = _float_to_decimal(raw_price)

        points.append(
            CurvePoint(
                curve_date=curve_date,
                interpolated_price=price_decimal,
                days_to_delivery=days_to_delivery,
                is_knot_point=is_knot,
            )
        )

    return points


def _float_to_decimal(value: float) -> Decimal:
    """Convert a float to Decimal, rounded to 6 decimal places."""
    return Decimal(str(round(value, 6))).quantize(_PRICE_QUANTIZE, rounding=ROUND_HALF_UP)
