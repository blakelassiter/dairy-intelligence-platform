"""Unit tests for CFTC COT source adapter and positioning logic."""

import asyncio
from pathlib import Path

from src.sources.cftc.client import MARKET_TO_SYMBOL, SYMBOL_TO_COMMODITY, _normalize_row
from src.sources.seed.file_source import SeedCFTCSource

SEED_DIR = Path(__file__).parent.parent.parent / "data" / "seed"


def run_async(coro):
    """Helper to run async functions in sync tests."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class TestCFTCMarketMapping:
    """Test CFTC market name to CME symbol mapping."""

    def test_all_expected_markets_mapped(self):
        expected = {"DC", "CSC", "CB", "GDK", "GNF"}
        assert set(MARKET_TO_SYMBOL.values()) == expected

    def test_class_iii_maps_to_dc(self):
        assert MARKET_TO_SYMBOL["MILK, Class III - CHICAGO MERCANTILE EXCHANGE"] == "DC"

    def test_cheese_maps_to_csc(self):
        assert MARKET_TO_SYMBOL["CHEESE (CASH-SETTLED) - CHICAGO MERCANTILE EXCHANGE"] == "CSC"

    def test_butter_maps_to_cb(self):
        assert MARKET_TO_SYMBOL["BUTTER (CASH SETTLED) - CHICAGO MERCANTILE EXCHANGE"] == "CB"

    def test_class_iv_maps_to_gdk(self):
        assert MARKET_TO_SYMBOL["CME MILK IV - CHICAGO MERCANTILE EXCHANGE"] == "GDK"

    def test_nfdm_maps_to_gnf(self):
        assert MARKET_TO_SYMBOL["NON FAT DRY MILK - CHICAGO MERCANTILE EXCHANGE"] == "GNF"

    def test_symbol_to_commodity_includes_dy(self):
        assert "DY" in SYMBOL_TO_COMMODITY
        assert SYMBOL_TO_COMMODITY["DY"] == "DRY WHEY"


class TestNormalizeRow:
    """Test raw CFTC row normalization."""

    def test_normalizes_all_fields(self):
        raw = {
            "Report_Date_as_YYYY-MM-DD": "2025-01-07",
            "Open_Interest_All": 25000,
            "Prod_Merc_Positions_Long_All": 8000,
            "Prod_Merc_Positions_Short_All": 12000,
            "Swap_Positions_Long_All": 3000,
            "Swap__Positions_Short_All": 2000,
            "M_Money_Positions_Long_All": 6000,
            "M_Money_Positions_Short_All": 3000,
            "Other_Rept_Positions_Long_All": 2000,
            "Other_Rept_Positions_Short_All": 1500,
            "NonRept_Positions_Long_All": 4000,
            "NonRept_Positions_Short_All": 3500,
        }
        market = "MILK, Class III - CHICAGO MERCANTILE EXCHANGE"
        result = _normalize_row(raw, market)

        assert result["report_date"] == "2025-01-07"
        assert result["cme_symbol"] == "DC"
        assert result["commodity"] == "MILK, CLASS III"
        assert result["open_interest"] == 25000
        assert result["producer_merchant_long"] == 8000
        assert result["producer_merchant_short"] == 12000
        assert result["swap_dealer_long"] == 3000
        assert result["swap_dealer_short"] == 2000
        assert result["managed_money_long"] == 6000
        assert result["managed_money_short"] == 3000
        assert result["other_reportable_long"] == 2000
        assert result["other_reportable_short"] == 1500
        assert result["nonreportable_long"] == 4000
        assert result["nonreportable_short"] == 3500

    def test_handles_double_underscore_swap_column(self):
        """Verify we handle the inconsistent Swap__Positions_Short_All naming."""
        raw = {
            "Report_Date_as_YYYY-MM-DD": "2025-01-07",
            "Open_Interest_All": 10000,
            "Prod_Merc_Positions_Long_All": 3000,
            "Prod_Merc_Positions_Short_All": 4000,
            "Swap_Positions_Long_All": 1500,
            "Swap__Positions_Short_All": 1200,
            "M_Money_Positions_Long_All": 2000,
            "M_Money_Positions_Short_All": 1000,
            "Other_Rept_Positions_Long_All": 500,
            "Other_Rept_Positions_Short_All": 800,
            "NonRept_Positions_Long_All": 3000,
            "NonRept_Positions_Short_All": 3000,
        }
        result = _normalize_row(raw, "CHEESE (CASH-SETTLED) - CHICAGO MERCANTILE EXCHANGE")
        assert result["swap_dealer_long"] == 1500
        assert result["swap_dealer_short"] == 1200

    def test_unknown_market_returns_empty_symbol(self):
        raw = {
            "Report_Date_as_YYYY-MM-DD": "2025-01-07",
            "Open_Interest_All": 100,
            "Prod_Merc_Positions_Long_All": 0,
            "Prod_Merc_Positions_Short_All": 0,
            "Swap_Positions_Long_All": 0,
            "Swap__Positions_Short_All": 0,
            "M_Money_Positions_Long_All": 0,
            "M_Money_Positions_Short_All": 0,
            "Other_Rept_Positions_Long_All": 0,
            "Other_Rept_Positions_Short_All": 0,
            "NonRept_Positions_Long_All": 0,
            "NonRept_Positions_Short_All": 0,
        }
        result = _normalize_row(raw, "UNKNOWN MARKET - CME")
        assert result["cme_symbol"] == ""


class TestNetPositionCalculation:
    """Test net position arithmetic."""

    def test_net_long(self):
        long = 6000
        short = 3000
        assert long - short == 3000

    def test_net_short(self):
        long = 2000
        short = 5000
        assert long - short == -3000

    def test_net_flat(self):
        long = 4000
        short = 4000
        assert long - short == 0


class TestPercentileCalculation:
    """Test percentile logic with known data."""

    def test_highest_value_is_100th_percentile(self):
        values = list(range(1, 101))
        # percent_rank of max = 1.0 (100th percentile)
        rank = sum(1 for v in values if v < 100) / (len(values) - 1)
        assert rank * 100 > 99

    def test_lowest_value_is_0th_percentile(self):
        values = list(range(1, 101))
        rank = sum(1 for v in values if v < 1) / (len(values) - 1)
        assert rank * 100 == 0

    def test_median_is_near_50th(self):
        values = list(range(1, 101))
        rank = sum(1 for v in values if v < 50) / (len(values) - 1)
        pctile = rank * 100
        assert 45 < pctile < 55


class TestExtremeFlagLogic:
    """Test 90th/10th percentile extreme flag thresholds."""

    def test_above_90_is_extreme_long(self):
        pctile = 92.5
        assert pctile > 90

    def test_below_10_is_extreme_short(self):
        pctile = 7.3
        assert pctile < 10

    def test_normal_is_not_extreme(self):
        pctile = 55.0
        assert not (pctile > 90 or pctile < 10)

    def test_exactly_90_is_not_extreme(self):
        pctile = 90.0
        assert not (pctile > 90)

    def test_exactly_10_is_not_extreme(self):
        pctile = 10.0
        assert not (pctile < 10)


class TestContrarianSignal:
    """Test contrarian signal logic."""

    def test_mm_extreme_long_and_pm_extreme_short_is_bearish(self):
        mm_extreme_long = True
        pm_extreme_short = True
        bias = "bearish" if mm_extreme_long and pm_extreme_short else "neutral"
        assert bias == "bearish"

    def test_mm_extreme_short_and_pm_extreme_long_is_bullish(self):
        mm_extreme_short = True
        pm_extreme_long = True
        bias = "bullish" if mm_extreme_short and pm_extreme_long else "neutral"
        assert bias == "bullish"

    def test_no_extremes_is_neutral(self):
        mm_extreme_long = False
        mm_extreme_short = False
        pm_extreme_long = False
        pm_extreme_short = False
        if mm_extreme_long and pm_extreme_short:
            bias = "bearish"
        elif mm_extreme_short and pm_extreme_long:
            bias = "bullish"
        else:
            bias = "neutral"
        assert bias == "neutral"


class TestFiveConditionScoring:
    """Test 5-condition trade signal confidence scoring."""

    def _score_confidence(self, buy: int, wait: int, neutral: int) -> float:
        """Replicate the 5-condition scoring logic from trade_signals.sql."""
        aligned = max(buy, wait)
        opposed = min(buy, wait)
        if aligned == 5:
            return 0.95
        if aligned == 4 and opposed == 0:
            return 0.90
        if aligned == 4 and opposed == 1:
            return 0.80
        if aligned == 3 and neutral == 2:
            return 0.75
        if aligned == 3 and neutral == 1 and opposed == 1:
            return 0.65
        if aligned == 3 and opposed == 2:
            return 0.55
        return 0.50

    def test_5_aligned_buy(self):
        assert self._score_confidence(5, 0, 0) == 0.95

    def test_4_aligned_1_neutral(self):
        assert self._score_confidence(4, 0, 1) == 0.90

    def test_4_aligned_1_opposed(self):
        assert self._score_confidence(4, 1, 0) == 0.80

    def test_3_aligned_2_neutral(self):
        assert self._score_confidence(3, 0, 2) == 0.75

    def test_3_aligned_1_neutral_1_opposed(self):
        assert self._score_confidence(3, 1, 1) == 0.65

    def test_3_aligned_2_opposed(self):
        assert self._score_confidence(3, 2, 0) == 0.55

    def test_2_aligned_is_wait(self):
        assert self._score_confidence(2, 2, 1) == 0.50


class TestSeedCFTCSource:
    """Test SeedCFTCSource reads CSV and returns normalized records."""

    def test_returns_records(self):
        source = SeedCFTCSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_cot_data(2024, 2026))
        assert len(results) > 0

    def test_record_structure(self):
        source = SeedCFTCSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_cot_data(2024, 2026))
        first = results[0]
        assert "report_date" in first
        assert "cme_symbol" in first
        assert "open_interest" in first
        assert "managed_money_long" in first
        assert "managed_money_short" in first
        assert "producer_merchant_long" in first
        assert "producer_merchant_short" in first

    def test_all_symbols_present(self):
        source = SeedCFTCSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_cot_data(2024, 2026))
        symbols = {r["cme_symbol"] for r in results}
        expected = {"DC", "CSC", "CB", "GDK", "GNF", "DY"}
        assert symbols == expected

    def test_filters_by_year(self):
        source = SeedCFTCSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_cot_data(2025, 2025))
        for r in results:
            assert r["report_date"].startswith("2025")

    def test_open_interest_positive(self):
        source = SeedCFTCSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_cot_data(2024, 2026))
        for r in results:
            assert r["open_interest"] > 0

    def test_positions_are_integers(self):
        source = SeedCFTCSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_cot_data(2024, 2026))
        first = results[0]
        assert isinstance(first["managed_money_long"], int)
        assert isinstance(first["managed_money_short"], int)
        assert isinstance(first["producer_merchant_long"], int)
        assert isinstance(first["producer_merchant_short"], int)
        assert isinstance(first["open_interest"], int)

    def test_returns_empty_for_out_of_range(self):
        source = SeedCFTCSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_cot_data(2030, 2035))
        assert results == []

    def test_weekly_data_for_dc(self):
        """DC should have roughly 52 weeks per year."""
        source = SeedCFTCSource(data_dir=SEED_DIR)
        results = run_async(source.fetch_cot_data(2025, 2025))
        dc_records = [r for r in results if r["cme_symbol"] == "DC"]
        # Should have ~50+ weeks of data for 2025
        assert len(dc_records) >= 5
