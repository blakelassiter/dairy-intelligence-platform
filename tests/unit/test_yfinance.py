"""Unit tests for Yahoo Finance settlement source adapter.

Tests symbol generation, response parsing, error handling and seed fallback.
All yfinance calls are mocked to avoid hitting the real API in CI.
"""

import asyncio
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pandas as pd

from src.models.pydantic.settlements import SettlementPrice
from src.sources.yfinance.client import (
    MONTH_CODES,
    YFinanceSettlementSource,
    generate_contract_symbols,
)


def run_async(coro):
    """Helper to run async functions in sync tests."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class TestMonthCodes:
    """Test month code mapping covers all 12 months."""

    def test_all_months_mapped(self):
        assert len(MONTH_CODES) == 12
        for month in range(1, 13):
            assert month in MONTH_CODES

    def test_standard_futures_codes(self):
        expected = {
            1: "F",
            2: "G",
            3: "H",
            4: "J",
            5: "K",
            6: "M",
            7: "N",
            8: "Q",
            9: "U",
            10: "V",
            11: "X",
            12: "Z",
        }
        assert expected == MONTH_CODES


class TestGenerateContractSymbols:
    """Test Yahoo Finance symbol generation for contract months."""

    def test_generates_correct_format(self):
        symbols = generate_contract_symbols("DC", months_back=1, months_forward=1)
        for yahoo_sym, _contract_date in symbols:
            assert yahoo_sym.endswith(".CME")
            assert yahoo_sym.startswith("DC")

    def test_contract_date_is_first_of_month(self):
        symbols = generate_contract_symbols("DC", months_back=3, months_forward=3)
        for _, contract_date in symbols:
            assert contract_date.day == 1

    def test_multi_char_symbol(self):
        symbols = generate_contract_symbols("CSC", months_back=1, months_forward=1)
        for yahoo_sym, _ in symbols:
            assert yahoo_sym.startswith("CSC")
            assert yahoo_sym.endswith(".CME")

    def test_symbol_count_matches_range(self):
        # 3 months back + current month + 3 months forward = ~7 symbols
        symbols = generate_contract_symbols("DC", months_back=3, months_forward=3)
        assert len(symbols) >= 6
        assert len(symbols) <= 8

    def test_year_code_is_two_digits(self):
        symbols = generate_contract_symbols("DC", months_back=1, months_forward=1)
        for yahoo_sym, _ in symbols:
            # Symbol format: DC{MONTH_CODE}{YY}.CME
            # Strip prefix and suffix, get last 2 chars before .CME
            base = yahoo_sym.replace(".CME", "")
            year_part = base[-2:]
            assert year_part.isdigit()
            assert len(year_part) == 2

    def test_generates_symbols_for_all_instruments(self):
        for symbol in ["DC", "CSC", "CB", "DY", "GDK", "GNF", "BLK"]:
            symbols = generate_contract_symbols(symbol, months_back=1, months_forward=1)
            assert len(symbols) > 0
            for yahoo_sym, _ in symbols:
                assert yahoo_sym.startswith(symbol)


class TestYFinanceSettlementSource:
    """Test the settlement source with mocked yfinance calls."""

    def _make_mock_history(self, dates_and_prices: list[tuple[str, float]]) -> pd.DataFrame:
        """Create a mock DataFrame matching yfinance Ticker.history() output."""
        index = pd.DatetimeIndex([d for d, _ in dates_and_prices])
        data = {
            "Open": [p * 0.99 for _, p in dates_and_prices],
            "High": [p * 1.01 for _, p in dates_and_prices],
            "Low": [p * 0.98 for _, p in dates_and_prices],
            "Close": [p for _, p in dates_and_prices],
            "Volume": [100 for _ in dates_and_prices],
        }
        return pd.DataFrame(data, index=index)

    @patch("src.sources.yfinance.client.yf")
    @patch("src.sources.yfinance.client.time")
    def test_returns_settlement_prices(self, mock_time, mock_yf):
        mock_ticker = MagicMock()
        mock_ticker.history.return_value = self._make_mock_history(
            [
                ("2025-01-15", 19.50),
                ("2025-01-16", 19.75),
            ]
        )
        mock_yf.Ticker.return_value = mock_ticker

        source = YFinanceSettlementSource(delay_seconds=0, months_back=1, months_forward=1)
        results = run_async(source.fetch_settlements("DC", date(2025, 1, 1), date(2025, 12, 31)))

        assert len(results) > 0
        assert all(isinstance(r, SettlementPrice) for r in results)

    @patch("src.sources.yfinance.client.yf")
    @patch("src.sources.yfinance.client.time")
    def test_prices_are_decimal(self, mock_time, mock_yf):
        mock_ticker = MagicMock()
        mock_ticker.history.return_value = self._make_mock_history(
            [
                ("2025-01-15", 19.50),
            ]
        )
        mock_yf.Ticker.return_value = mock_ticker

        source = YFinanceSettlementSource(delay_seconds=0, months_back=1, months_forward=1)
        results = run_async(source.fetch_settlements("DC", date(2025, 1, 1), date(2025, 12, 31)))

        for r in results:
            assert isinstance(r.price, Decimal)

    @patch("src.sources.yfinance.client.yf")
    @patch("src.sources.yfinance.client.time")
    def test_filters_by_date_range(self, mock_time, mock_yf):
        mock_ticker = MagicMock()
        mock_ticker.history.return_value = self._make_mock_history(
            [
                ("2024-12-31", 19.00),
                ("2025-01-15", 19.50),
                ("2025-02-15", 20.00),
            ]
        )
        mock_yf.Ticker.return_value = mock_ticker

        source = YFinanceSettlementSource(delay_seconds=0, months_back=1, months_forward=1)
        results = run_async(source.fetch_settlements("DC", date(2025, 1, 1), date(2025, 1, 31)))

        for r in results:
            assert r.settlement_date >= date(2025, 1, 1)
            assert r.settlement_date <= date(2025, 1, 31)

    @patch("src.sources.yfinance.client.yf")
    @patch("src.sources.yfinance.client.time")
    def test_handles_empty_history(self, mock_time, mock_yf):
        mock_ticker = MagicMock()
        mock_ticker.history.return_value = pd.DataFrame()
        mock_yf.Ticker.return_value = mock_ticker

        source = YFinanceSettlementSource(delay_seconds=0, months_back=1, months_forward=1)
        results = run_async(source.fetch_settlements("DC", date(2025, 1, 1), date(2025, 12, 31)))

        assert results == []

    @patch("src.sources.yfinance.client.yf")
    @patch("src.sources.yfinance.client.time")
    def test_handles_fetch_exception(self, mock_time, mock_yf):
        mock_ticker = MagicMock()
        mock_ticker.history.side_effect = Exception("Network error")
        mock_yf.Ticker.return_value = mock_ticker

        source = YFinanceSettlementSource(delay_seconds=0, months_back=1, months_forward=1)
        results = run_async(source.fetch_settlements("DC", date(2025, 1, 1), date(2025, 12, 31)))

        assert results == []

    @patch("src.sources.yfinance.client.yf")
    @patch("src.sources.yfinance.client.time")
    def test_skips_zero_prices(self, mock_time, mock_yf):
        mock_ticker = MagicMock()
        index = pd.DatetimeIndex(["2025-01-15", "2025-01-16"])
        data = {
            "Open": [19.0, 0.0],
            "High": [20.0, 0.0],
            "Low": [18.0, 0.0],
            "Close": [19.50, 0.0],
            "Volume": [100, 0],
        }
        mock_ticker.history.return_value = pd.DataFrame(data, index=index)
        mock_yf.Ticker.return_value = mock_ticker

        source = YFinanceSettlementSource(delay_seconds=0, months_back=1, months_forward=1)
        results = run_async(source.fetch_settlements("DC", date(2025, 1, 1), date(2025, 12, 31)))

        prices = [r.price for r in results]
        assert Decimal("0") not in prices

    def test_unknown_symbol_returns_empty(self):
        source = YFinanceSettlementSource(delay_seconds=0, months_back=1, months_forward=1)
        results = run_async(
            source.fetch_settlements("INVALID", date(2025, 1, 1), date(2025, 12, 31))
        )
        assert results == []

    @patch("src.sources.yfinance.client.yf")
    @patch("src.sources.yfinance.client.time")
    def test_commodity_symbol_preserved(self, mock_time, mock_yf):
        mock_ticker = MagicMock()
        mock_ticker.history.return_value = self._make_mock_history(
            [
                ("2025-01-15", 2.15),
            ]
        )
        mock_yf.Ticker.return_value = mock_ticker

        source = YFinanceSettlementSource(delay_seconds=0, months_back=1, months_forward=1)
        results = run_async(source.fetch_settlements("CSC", date(2025, 1, 1), date(2025, 12, 31)))

        for r in results:
            assert r.commodity_symbol == "CSC"

    @patch("src.sources.yfinance.client.yf")
    @patch("src.sources.yfinance.client.time")
    def test_contract_month_is_first_of_month(self, mock_time, mock_yf):
        mock_ticker = MagicMock()
        mock_ticker.history.return_value = self._make_mock_history(
            [
                ("2025-01-15", 19.50),
            ]
        )
        mock_yf.Ticker.return_value = mock_ticker

        source = YFinanceSettlementSource(delay_seconds=0, months_back=1, months_forward=1)
        results = run_async(source.fetch_settlements("DC", date(2025, 1, 1), date(2025, 12, 31)))

        for r in results:
            assert r.contract_month.day == 1


class TestSeedFallback:
    """Test that seed source still works as fallback."""

    def test_seed_source_returns_data(self):
        from pathlib import Path

        from src.sources.seed.file_source import SeedSettlementSource

        seed_dir = Path(__file__).parent.parent.parent / "data" / "seed"
        source = SeedSettlementSource(data_dir=seed_dir)
        results = run_async(source.fetch_settlements("DC", date(2024, 8, 1), date(2026, 2, 18)))
        assert len(results) > 0

    def test_resource_returns_seed_in_seed_mode(self):
        from pipelines.resources import SettlementSourceResource

        resource = SettlementSourceResource(data_source_mode="seed")
        source = resource.get_source()
        assert type(source).__name__ == "SeedSettlementSource"

    def test_resource_returns_yfinance_in_live_mode(self):
        from pipelines.resources import SettlementSourceResource

        resource = SettlementSourceResource(data_source_mode="live")
        source = resource.get_source()
        assert type(source).__name__ == "YFinanceSettlementSource"
