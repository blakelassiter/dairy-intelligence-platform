"""Golden file tests for forward curve construction.

On first run, generates golden files. On subsequent runs, asserts exact match.
To regenerate golden files, delete them and rerun.
"""

import csv
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from src.curves.engine import construct_forward_curve

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"
GOLDEN_DIR = Path(__file__).parent


def _load_settlements(path: Path) -> tuple[list[date], list[Decimal]]:
    """Load settlement data from a CSV fixture file."""
    months: list[date] = []
    prices: list[Decimal] = []
    with open(path) as f:
        reader = csv.DictReader(f)
        for row in reader:
            months.append(date.fromisoformat(row["contract_month"]))
            prices.append(Decimal(row["settlement_price"]))
    return months, prices


def _curve_to_json(points: list) -> list[dict]:
    """Serialize curve points to JSON-friendly dicts."""
    return [
        {
            "curve_date": p.curve_date.isoformat(),
            "interpolated_price": str(p.interpolated_price),
            "days_to_delivery": p.days_to_delivery,
            "is_knot_point": p.is_knot_point,
        }
        for p in points
    ]


def test_class_iii_curve_matches_golden() -> None:
    """Given fixture settlements, curve output matches golden file exactly."""
    fixture_path = FIXTURES_DIR / "class_iii_settlements.csv"
    golden_path = GOLDEN_DIR / "class_iii_curve.json"

    months, prices = _load_settlements(fixture_path)
    as_of_date = date(2025, 10, 15)

    points = construct_forward_curve(
        contract_months=months,
        settlement_prices=prices,
        as_of_date=as_of_date,
        risk_free_rate=Decimal("0.0524"),
        method="cubic_spline",
    )

    actual = _curve_to_json(points)

    if not golden_path.exists():
        # First run - generate golden file
        golden_path.write_text(json.dumps(actual, indent=2))
        return

    expected = json.loads(golden_path.read_text())
    assert len(actual) == len(expected), (
        f"Point count mismatch: {len(actual)} actual vs {len(expected)} expected"
    )

    for i, (a, e) in enumerate(zip(actual, expected, strict=True)):
        assert a == e, f"Mismatch at point {i}: {a} != {e}"


def test_class_iii_pchip_matches_golden() -> None:
    """PCHIP curve output matches its golden file."""
    fixture_path = FIXTURES_DIR / "class_iii_settlements.csv"
    golden_path = GOLDEN_DIR / "class_iii_curve_pchip.json"

    months, prices = _load_settlements(fixture_path)
    as_of_date = date(2025, 10, 15)

    points = construct_forward_curve(
        contract_months=months,
        settlement_prices=prices,
        as_of_date=as_of_date,
        risk_free_rate=Decimal("0.0524"),
        method="pchip",
    )

    actual = _curve_to_json(points)

    if not golden_path.exists():
        golden_path.write_text(json.dumps(actual, indent=2))
        return

    expected = json.loads(golden_path.read_text())
    assert len(actual) == len(expected)

    for i, (a, e) in enumerate(zip(actual, expected, strict=True)):
        assert a == e, f"Mismatch at point {i}: {a} != {e}"


def test_crush_margin_matches_golden() -> None:
    """Crush margin calculation matches golden file."""
    golden_path = GOLDEN_DIR / "crush_margin.json"

    # Standard test cases
    test_cases = [
        {"milk": "18.00", "cheese": "1.80", "whey": "0.45"},
        {"milk": "20.00", "cheese": "2.00", "whey": "0.50"},
        {"milk": "16.00", "cheese": "1.60", "whey": "0.35"},
    ]

    results = []
    for case in test_cases:
        milk = Decimal(case["milk"])
        cheese = Decimal(case["cheese"])
        whey = Decimal(case["whey"])
        margin = (cheese * Decimal("10.0") + whey * Decimal("5.8")) - milk
        results.append(
            {
                "milk_price": case["milk"],
                "cheese_price": case["cheese"],
                "whey_price": case["whey"],
                "crush_margin": str(margin),
            }
        )

    if not golden_path.exists():
        golden_path.write_text(json.dumps(results, indent=2))
        return

    expected = json.loads(golden_path.read_text())
    assert results == expected
