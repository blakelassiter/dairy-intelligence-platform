"""Unit tests for the USDA value parser."""

from decimal import Decimal

import pytest

from src.models.pydantic.usda import USDASpecialValue
from src.sources.usda.parser import parse_usda_value


class TestParseUSDAValue:
    """Test parse_usda_value handles all USDA value formats."""

    def test_comma_separated_number(self):
        value, special = parse_usda_value("2,640,000")
        assert value == Decimal("2640000")
        assert special is None

    def test_withheld_d(self):
        value, special = parse_usda_value("(D)")
        assert value is None
        assert special == USDASpecialValue.WITHHELD

    def test_zero_z(self):
        value, special = parse_usda_value("(Z)")
        assert value == Decimal("0")
        assert special == USDASpecialValue.ZERO

    def test_not_available_na(self):
        value, special = parse_usda_value("(NA)")
        assert value is None
        assert special == USDASpecialValue.NOT_AVAILABLE

    def test_suppressed_s(self):
        value, special = parse_usda_value("(S)")
        assert value is None
        assert special == USDASpecialValue.SUPPRESSED

    def test_simple_decimal(self):
        value, special = parse_usda_value("18.50")
        assert value == Decimal("18.50")
        assert special is None

    def test_leading_trailing_whitespace(self):
        value, special = parse_usda_value("  1,234  ")
        assert value == Decimal("1234")
        assert special is None

    def test_whitespace_only_raises_value_error(self):
        with pytest.raises(ValueError, match="Empty value"):
            parse_usda_value("   ")

    def test_truly_invalid_raises_value_error(self):
        with pytest.raises(ValueError, match="Cannot parse"):
            parse_usda_value("not_a_number")

    def test_negative_value(self):
        value, special = parse_usda_value("-3.50")
        assert value == Decimal("-3.50")
        assert special is None

    def test_integer_value(self):
        value, special = parse_usda_value("42")
        assert value == Decimal("42")
        assert special is None

    def test_large_comma_number(self):
        value, special = parse_usda_value("2,640,000,000")
        assert value == Decimal("2640000000")
        assert special is None
