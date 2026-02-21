"""Unit tests for AMS DataMart NDPSR/FMMO parsing, commodity normalization and basis."""

import asyncio
from datetime import date
from decimal import Decimal
from pathlib import Path

from src.sources.ams.datamart import (
    NDPSR_PRODUCTS,
    AMSDataMartClient,
    _date_windows,
    _parse_ams_date,
    _parse_sales,
)
from src.sources.seed.file_source import SeedAMSSource

# Path to seed data
SEED_DIR = Path(__file__).parent.parent.parent / "data" / "seed"


def run_async(coro):
    """Helper to run async functions in sync tests."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# -- AMS date/value parsing tests -------------------------------------------


def test_parse_ams_date_valid() -> None:
    assert _parse_ams_date("01/10/2026") == date(2026, 1, 10)


def test_parse_ams_date_invalid() -> None:
    assert _parse_ams_date("not-a-date") is None


def test_parse_ams_date_empty() -> None:
    assert _parse_ams_date("") is None


def test_parse_sales_with_commas() -> None:
    assert _parse_sales("3,028,640") == 3028640


def test_parse_sales_without_commas() -> None:
    assert _parse_sales("3028640") == 3028640


def test_parse_sales_none() -> None:
    assert _parse_sales(None) is None


def test_parse_sales_empty() -> None:
    assert _parse_sales("") is None


# -- Date window pagination tests -------------------------------------------


def test_date_windows_short_range() -> None:
    windows = _date_windows(date(2025, 1, 1), date(2025, 3, 1))
    assert len(windows) == 1
    assert windows[0] == (date(2025, 1, 1), date(2025, 3, 1))


def test_date_windows_long_range() -> None:
    windows = _date_windows(date(2024, 1, 1), date(2025, 12, 31))
    assert len(windows) >= 4
    # First window starts at start_date
    assert windows[0][0] == date(2024, 1, 1)
    # Last window ends at end_date
    assert windows[-1][1] == date(2025, 12, 31)
    # No gaps between windows
    for i in range(len(windows) - 1):
        gap = (windows[i + 1][0] - windows[i][1]).days
        assert gap == 1


def test_date_windows_exactly_180_days() -> None:
    start = date(2025, 1, 1)
    end = start.replace(month=6, day=29)  # 179 days later
    windows = _date_windows(start, end)
    assert len(windows) == 1


# -- Commodity name normalization tests (7 products) -----------------------


COMMODITY_MAP = {
    "butter": "CB",
    "cheddar_blocks": "BLK",
    "cheddar_barrels": "CSC",
    "dry_whey": "DY",
    "nfdm": "GNF",
    "class_iii": "DC",
    "class_iv": "GDK",
}


def _normalize_product(ams_product: str) -> str | None:
    """Replicate the product normalization from mkt_ndpsr_prices.sql."""
    return COMMODITY_MAP.get(ams_product)


def test_butter_maps_to_cb() -> None:
    assert _normalize_product("butter") == "CB"


def test_cheddar_blocks_maps_to_blk() -> None:
    assert _normalize_product("cheddar_blocks") == "BLK"


def test_cheddar_barrels_maps_to_csc() -> None:
    assert _normalize_product("cheddar_barrels") == "CSC"


def test_dry_whey_maps_to_dy() -> None:
    assert _normalize_product("dry_whey") == "DY"


def test_nfdm_maps_to_gnf() -> None:
    assert _normalize_product("nfdm") == "GNF"


def test_class_iii_maps_to_dc() -> None:
    assert _normalize_product("class_iii") == "DC"


def test_class_iv_maps_to_gdk() -> None:
    assert _normalize_product("class_iv") == "GDK"


def test_unknown_product_maps_to_none() -> None:
    assert _normalize_product("yogurt") is None


def test_all_seven_symbols_covered() -> None:
    assert len(COMMODITY_MAP) == 7
    expected_symbols = {"CB", "BLK", "CSC", "DY", "GNF", "DC", "GDK"}
    assert set(COMMODITY_MAP.values()) == expected_symbols


# -- Basis calculation tests -----------------------------------------------


def _calculate_basis(spot: Decimal, futures: Decimal) -> Decimal:
    """Replicate basis = spot - futures."""
    return spot - futures


def test_basis_positive_when_spot_above_futures() -> None:
    """Spot above futures = positive basis (backwardation)."""
    basis = _calculate_basis(Decimal("1.8500"), Decimal("1.8200"))
    assert basis == Decimal("0.0300")


def test_basis_negative_when_spot_below_futures() -> None:
    """Spot below futures = negative basis (contango)."""
    basis = _calculate_basis(Decimal("1.7800"), Decimal("1.8200"))
    assert basis == Decimal("-0.0400")


def test_basis_zero_when_converged() -> None:
    """Spot equals futures = zero basis (convergence)."""
    basis = _calculate_basis(Decimal("1.8200"), Decimal("1.8200"))
    assert basis == Decimal("0.0000")


def test_basis_typical_range() -> None:
    """Dairy basis typically stays within +/- $0.20/lb."""
    basis = _calculate_basis(Decimal("2.0350"), Decimal("2.0100"))
    assert Decimal("-0.20") <= basis <= Decimal("0.20")


# -- Rolling average tests -------------------------------------------------


def _rolling_avg(values: list[Decimal], window: int = 4) -> Decimal | None:
    """Replicate rolling 4-period average from the market model."""
    if len(values) < window:
        return None
    subset = values[-window:]
    return sum(subset) / len(subset)


def test_rolling_4period_avg() -> None:
    values = [Decimal("1.60"), Decimal("1.65"), Decimal("1.70"), Decimal("1.75")]
    avg = _rolling_avg(values)
    assert avg == Decimal("1.675")


def test_rolling_avg_insufficient_data() -> None:
    values = [Decimal("1.60"), Decimal("1.65")]
    assert _rolling_avg(values) is None


def test_rolling_avg_uses_last_4() -> None:
    values = [
        Decimal("1.50"),
        Decimal("1.55"),
        Decimal("1.60"),
        Decimal("1.65"),
        Decimal("1.70"),
        Decimal("1.80"),
    ]
    avg = _rolling_avg(values)
    # Last 4: 1.60, 1.65, 1.70, 1.80
    assert avg == Decimal("1.6875")


# -- Period-over-period change tests ---------------------------------------


def _pop_change_pct(current: Decimal, previous: Decimal) -> Decimal:
    """Replicate period-over-period percentage change."""
    return round((current - previous) / previous * 100, 2)


def test_pop_increase() -> None:
    pct = _pop_change_pct(Decimal("1.85"), Decimal("1.80"))
    assert pct == Decimal("2.78")


def test_pop_decrease() -> None:
    pct = _pop_change_pct(Decimal("1.75"), Decimal("1.80"))
    assert pct == Decimal("-2.78")


def test_pop_no_change() -> None:
    pct = _pop_change_pct(Decimal("1.80"), Decimal("1.80"))
    assert pct == Decimal("0.00")


# -- AMS DataMart client response parsing tests ----------------------------


class TestAMSNDPSRParsing:
    """Test AMS DataMart NDPSR response parsing."""

    def test_parse_butter_record(self) -> None:
        client = AMSDataMartClient()
        raw = [
            {
                "Week Ending Date": "01/10/2026",
                "week_ending_date": "01/10/2026",
                "Butter_Price": "2.8450",
                "Butter_Sales": "3,028,640",
            }
        ]
        results = client._parse_ndpsr_records(raw, "butter", NDPSR_PRODUCTS["butter"])
        assert len(results) == 1
        assert results[0]["product"] == "butter"
        assert results[0]["price"] == "2.845"
        assert results[0]["sales_volume"] == 3028640
        assert results[0]["report_date"] == "2026-01-10"
        assert results[0]["frequency"] == "weekly"

    def test_parse_cheese_blocks_record(self) -> None:
        client = AMSDataMartClient()
        raw = [
            {
                "Week Ending Date": "01/10/2026",
                "cheese_40_Price": "1.7420",
                "cheese_40_Sales": "12,658,208",
            }
        ]
        results = client._parse_ndpsr_records(
            raw, "cheddar_blocks", NDPSR_PRODUCTS["cheddar_blocks"]
        )
        assert len(results) == 1
        assert results[0]["product"] == "cheddar_blocks"
        assert results[0]["price"] == "1.742"

    def test_parse_cheese_barrels_uses_weighted_price(self) -> None:
        client = AMSDataMartClient()
        raw = [
            {
                "Week Ending Date": "05/03/2025",
                "cheese_500_Wtd_Price": "1.8317",
                "cheese_500_Sales": "13,412,237",
            }
        ]
        results = client._parse_ndpsr_records(
            raw, "cheddar_barrels", NDPSR_PRODUCTS["cheddar_barrels"]
        )
        assert len(results) == 1
        assert results[0]["product"] == "cheddar_barrels"

    def test_parse_dry_whey_record(self) -> None:
        client = AMSDataMartClient()
        raw = [
            {
                "Week Ending Date": "01/10/2026",
                "whey_Price": "0.7073",
                "whey_Sales": "5,787,380",
            }
        ]
        results = client._parse_ndpsr_records(raw, "dry_whey", NDPSR_PRODUCTS["dry_whey"])
        assert len(results) == 1
        assert results[0]["product"] == "dry_whey"

    def test_parse_nfdm_record(self) -> None:
        client = AMSDataMartClient()
        raw = [
            {
                "Week Ending Date": "01/10/2026",
                "nonfat_milk_Price": "1.1794",
                "nonfat_milk_Sales": "16,784,007",
            }
        ]
        results = client._parse_ndpsr_records(raw, "nfdm", NDPSR_PRODUCTS["nfdm"])
        assert len(results) == 1
        assert results[0]["product"] == "nfdm"

    def test_skips_null_price_records(self) -> None:
        client = AMSDataMartClient()
        raw = [
            {
                "Week Ending Date": "01/10/2026",
                "Butter_Price": None,
                "Butter_Sales": "3,028,640",
            }
        ]
        results = client._parse_ndpsr_records(raw, "butter", NDPSR_PRODUCTS["butter"])
        assert len(results) == 0

    def test_skips_missing_date(self) -> None:
        client = AMSDataMartClient()
        raw = [
            {
                "Butter_Price": "2.8450",
                "Butter_Sales": "3,028,640",
            }
        ]
        results = client._parse_ndpsr_records(raw, "butter", NDPSR_PRODUCTS["butter"])
        assert len(results) == 0


class TestAMSFMMOParsing:
    """Test AMS DataMart FMMO class price response parsing."""

    def test_parse_class_iii_and_iv(self) -> None:
        client = AMSDataMartClient()
        raw = [
            {
                "week_ending_date": "01/31/2026",
                "report_year": 2026,
                "report_month": "Jan",
                "class_3_Price": "14.59",
                "class_4_Price": "13.55",
            }
        ]
        results = client._parse_fmmo_records(raw)
        assert len(results) == 2
        products = {r["product"] for r in results}
        assert products == {"class_iii", "class_iv"}

    def test_fmmo_date_construction(self) -> None:
        client = AMSDataMartClient()
        raw = [
            {
                "report_year": 2025,
                "report_month": "Jun",
                "class_3_Price": "20.52",
                "class_4_Price": "22.34",
            }
        ]
        results = client._parse_fmmo_records(raw)
        assert all(r["report_date"] == "2025-06-01" for r in results)

    def test_fmmo_frequency_is_monthly(self) -> None:
        client = AMSDataMartClient()
        raw = [
            {
                "report_year": 2025,
                "report_month": "Jan",
                "class_3_Price": "18.15",
                "class_4_Price": "20.12",
            }
        ]
        results = client._parse_fmmo_records(raw)
        assert all(r["frequency"] == "monthly" for r in results)

    def test_fmmo_unit_is_cwt(self) -> None:
        client = AMSDataMartClient()
        raw = [
            {
                "report_year": 2025,
                "report_month": "Jan",
                "class_3_Price": "18.15",
                "class_4_Price": "20.12",
            }
        ]
        results = client._parse_fmmo_records(raw)
        assert all(r["unit"] == "$/cwt" for r in results)

    def test_skips_missing_year(self) -> None:
        client = AMSDataMartClient()
        raw = [
            {
                "report_month": "Jan",
                "class_3_Price": "18.15",
            }
        ]
        results = client._parse_fmmo_records(raw)
        assert len(results) == 0

    def test_skips_invalid_month(self) -> None:
        client = AMSDataMartClient()
        raw = [
            {
                "report_year": 2025,
                "report_month": "Invalid",
                "class_3_Price": "18.15",
            }
        ]
        results = client._parse_fmmo_records(raw)
        assert len(results) == 0


# -- Seed data tests -------------------------------------------------------


class TestSeedAMSData:
    """Test that seed CSV data for AMS NDPSR/FMMO prices is readable and valid."""

    def test_returns_records(self) -> None:
        source = SeedAMSSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_all_prices(date(2024, 1, 1), date(2026, 12, 31)))
        assert len(results) > 0

    def test_all_seven_products_have_data(self) -> None:
        source = SeedAMSSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_all_prices(date(2024, 1, 1), date(2026, 12, 31)))
        products = {r["product"] for r in results}
        expected = {
            "butter",
            "cheddar_blocks",
            "cheddar_barrels",
            "dry_whey",
            "nfdm",
            "class_iii",
            "class_iv",
        }
        assert products == expected

    def test_ndpsr_products_are_weekly(self) -> None:
        source = SeedAMSSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_ndpsr_prices(date(2024, 1, 1), date(2026, 12, 31)))
        assert all(r["frequency"] == "weekly" for r in results)

    def test_fmmo_products_are_monthly(self) -> None:
        source = SeedAMSSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_fmmo_prices(date(2024, 1, 1), date(2026, 12, 31)))
        assert all(r["frequency"] == "monthly" for r in results)

    def test_ndpsr_prices_per_lb_range(self) -> None:
        """NDPSR dairy prices per lb should be between $0.10 and $10.00."""
        source = SeedAMSSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_ndpsr_prices(date(2024, 1, 1), date(2026, 12, 31)))
        for r in results:
            price = Decimal(r["price"])
            assert Decimal("0.10") <= price <= Decimal("10.00"), (
                f"Price {price} out of range for {r['product']}"
            )

    def test_fmmo_prices_per_cwt_range(self) -> None:
        """FMMO class prices per cwt should be between $5.00 and $40.00."""
        source = SeedAMSSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_fmmo_prices(date(2024, 1, 1), date(2026, 12, 31)))
        for r in results:
            price = Decimal(r["price"])
            assert Decimal("5.00") <= price <= Decimal("40.00"), (
                f"Price {price} out of range for {r['product']}"
            )

    def test_date_filter_works(self) -> None:
        source = SeedAMSSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_all_prices(date(2025, 6, 1), date(2025, 6, 30)))
        for r in results:
            d = date.fromisoformat(r["report_date"])
            assert date(2025, 6, 1) <= d <= date(2025, 6, 30)

    def test_butter_record_count(self) -> None:
        """Butter should have 26 weekly records (Jan 2024 - Feb 2026)."""
        source = SeedAMSSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_ndpsr_prices(date(2024, 1, 1), date(2026, 12, 31)))
        butter = [r for r in results if r["product"] == "butter"]
        assert len(butter) == 26

    def test_class_iii_record_count(self) -> None:
        """Class III should have 26 monthly records."""
        source = SeedAMSSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_fmmo_prices(date(2024, 1, 1), date(2026, 12, 31)))
        class_iii = [r for r in results if r["product"] == "class_iii"]
        assert len(class_iii) == 26

    def test_sales_volume_present_for_ndpsr(self) -> None:
        source = SeedAMSSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_ndpsr_prices(date(2024, 1, 1), date(2026, 12, 31)))
        for r in results:
            assert r["sales_volume"] is not None
            assert r["sales_volume"] > 0

    def test_sales_volume_none_for_fmmo(self) -> None:
        source = SeedAMSSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_fmmo_prices(date(2024, 1, 1), date(2026, 12, 31)))
        for r in results:
            assert r["sales_volume"] is None
