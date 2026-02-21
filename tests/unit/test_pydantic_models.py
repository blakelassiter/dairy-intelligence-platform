"""Unit tests for Pydantic models.

Tests strict mode enforcement, USDA special value handling
and CommoditySpec validation.
"""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from src.models.pydantic.commodities import CommoditySpec
from src.models.pydantic.settlements import SettlementPrice
from src.models.pydantic.usda import USDARecord, USDASpecialValue


class TestSettlementPriceStrictMode:
    """Verify strict mode rejects float where Decimal is expected."""

    def test_accepts_decimal_price(self, sample_settlement_date, sample_contract_month):
        settlement = SettlementPrice(
            commodity_symbol="DC",
            contract_month=sample_contract_month,
            settlement_date=sample_settlement_date,
            price=Decimal("18.50"),
            volume=100,
            open_interest=5000,
        )
        assert settlement.price == Decimal("18.50")

    def test_rejects_float_price(self, sample_settlement_date, sample_contract_month):
        """Strict mode must reject float - this is the core financial safety guarantee."""
        with pytest.raises(ValidationError, match="Decimal"):
            SettlementPrice(
                commodity_symbol="DC",
                contract_month=sample_contract_month,
                settlement_date=sample_settlement_date,
                price=18.50,  # type: ignore[arg-type]
                volume=100,
                open_interest=5000,
            )

    def test_rejects_string_price(self, sample_settlement_date, sample_contract_month):
        with pytest.raises(ValidationError):
            SettlementPrice(
                commodity_symbol="DC",
                contract_month=sample_contract_month,
                settlement_date=sample_settlement_date,
                price="18.50",  # type: ignore[arg-type]
                volume=100,
                open_interest=5000,
            )

    def test_volume_and_open_interest_optional(self, sample_settlement_date, sample_contract_month):
        settlement = SettlementPrice(
            commodity_symbol="DC",
            contract_month=sample_contract_month,
            settlement_date=sample_settlement_date,
            price=Decimal("18.50"),
        )
        assert settlement.volume is None
        assert settlement.open_interest is None

    def test_accepts_none_volume(self, sample_settlement_date, sample_contract_month):
        settlement = SettlementPrice(
            commodity_symbol="DC",
            contract_month=sample_contract_month,
            settlement_date=sample_settlement_date,
            price=Decimal("18.50"),
            volume=None,
        )
        assert settlement.volume is None


class TestUSDARecordSpecialValues:
    """Test USDA special value handling per data-sources.md spec."""

    def _make_record(self, raw_value: str) -> USDARecord:
        return USDARecord(
            commodity_desc="MILK",
            statisticcat_desc="PRODUCTION",
            year=2025,
            freq_desc="MONTHLY",
            reference_period_desc="JAN",
            raw_value=raw_value,
        )

    def test_withheld_d_sets_none_and_special_value(self):
        record = self._make_record("(D)")
        assert record.value is None
        assert record.special_value == USDASpecialValue.WITHHELD

    def test_zero_round_z_sets_zero_and_special_value(self):
        record = self._make_record("(Z)")
        assert record.value == Decimal("0")
        assert record.special_value == USDASpecialValue.ZERO

    def test_not_available_na_sets_none_and_special_value(self):
        record = self._make_record("(NA)")
        assert record.value is None
        assert record.special_value == USDASpecialValue.NOT_AVAILABLE

    def test_suppressed_s_sets_none_and_special_value(self):
        record = self._make_record("(S)")
        assert record.value is None
        assert record.special_value == USDASpecialValue.SUPPRESSED

    def test_comma_separated_number_parsed(self):
        record = self._make_record("2,640,000,000")
        assert record.value == Decimal("2640000000")
        assert record.special_value is None

    def test_simple_decimal_parsed(self):
        record = self._make_record("19.85")
        assert record.value == Decimal("19.85")
        assert record.special_value is None

    def test_negative_value_parsed(self):
        record = self._make_record("-3.50")
        assert record.value == Decimal("-3.50")

    def test_whitespace_trimmed(self):
        record = self._make_record("  1,234  ")
        assert record.value == Decimal("1234")

    def test_garbage_value_returns_none(self):
        record = self._make_record("not_a_number")
        assert record.value is None
        assert record.special_value is None


class TestCommoditySpec:
    """Validate CommoditySpec model constraints."""

    def test_valid_class_iii_spec(self, class_iii_spec):
        assert class_iii_spec.symbol == "DC"
        assert class_iii_spec.asset_class == "dairy"
        assert class_iii_spec.contract_size == Decimal("200000")

    def test_accepts_plain_string_asset_class(self):
        """CommoditySpec uses plain str, not enums - commodity-agnostic."""
        spec = CommoditySpec(
            symbol="CL",
            name="WTI Crude Oil",
            asset_class="energy",
            exchange="NYMEX",
            contract_size=Decimal("1000"),
            price_unit="$/bbl",
            tick_size=Decimal("0.01"),
            contract_months=12,
            settlement_type="physical",
        )
        assert spec.asset_class == "energy"

    def test_rejects_float_contract_size(self):
        """Strict mode must reject float for Decimal fields."""
        with pytest.raises(ValidationError, match="Decimal"):
            CommoditySpec(
                symbol="DC",
                name="Class III Milk",
                asset_class="dairy",
                exchange="CME",
                contract_size=200000.0,  # type: ignore[arg-type]
                price_unit="$/cwt",
                tick_size=Decimal("0.01"),
                contract_months=24,
                settlement_type="cash",
            )

    def test_all_dairy_instruments_valid(self):
        """Verify all 7 dairy instruments from ADR docs can be constructed."""
        dairy_specs = [
            ("DC", "Class III Milk", 200000, "$/cwt", "0.01"),
            ("GDK", "Class IV Milk", 200000, "$/cwt", "0.01"),
            ("CSC", "Cash-Settled Cheese", 20000, "$/lb", "0.001"),
            ("BLK", "Block Cheese", 20000, "$/lb", "0.001"),
            ("CB", "Cash-Settled Butter", 20000, "$/lb", "0.0025"),
            ("GNF", "Nonfat Dry Milk", 44000, "$/lb", "0.0025"),
            ("DY", "Dry Whey", 44000, "$/lb", "0.0025"),
        ]
        for symbol, name, size, unit, tick in dairy_specs:
            spec = CommoditySpec(
                symbol=symbol,
                name=name,
                asset_class="dairy",
                exchange="CME",
                contract_size=Decimal(str(size)),
                price_unit=unit,
                tick_size=Decimal(tick),
                contract_months=24,
                settlement_type="cash",
            )
            assert spec.symbol == symbol
