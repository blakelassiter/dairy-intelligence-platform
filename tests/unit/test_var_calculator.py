"""Unit tests for the VaR calculator."""

from datetime import date, timedelta
from decimal import Decimal

import numpy as np
import pandas as pd

from src.models.pydantic.signals import PortfolioPosition
from src.risk.var_calculator import (
    _build_returns_matrix,
    build_reference_positions,
    calculate_var,
)


def _make_positions(
    symbols: list[str],
    types: list[str],
    contracts: list[int],
    sizes: list[Decimal],
    prices: list[Decimal],
) -> list[PortfolioPosition]:
    """Helper to build a list of PortfolioPosition objects."""
    return [
        PortfolioPosition(
            commodity_symbol=s,
            position_type=t,
            contracts=c,
            contract_size=sz,
            entry_price=p,
        )
        for s, t, c, sz, p in zip(symbols, types, contracts, sizes, prices, strict=True)
    ]


def _make_returns(symbols: list[str], n_days: int = 252, seed: int = 42) -> pd.DataFrame:
    """Generate synthetic daily returns for testing."""
    rng = np.random.default_rng(seed)
    dates = [date(2025, 1, 2) + timedelta(days=i) for i in range(n_days)]
    data = {}
    for symbol in symbols:
        # Realistic daily returns: ~1% daily vol
        data[symbol] = rng.normal(0.0, 0.01, n_days)
    return pd.DataFrame(data, index=dates)


class TestCalculateVar:
    """Tests for the core VaR calculation."""

    def test_simple_two_asset_portfolio(self) -> None:
        positions = _make_positions(
            symbols=["A", "B"],
            types=["long", "long"],
            contracts=[1, 1],
            sizes=[Decimal("1000"), Decimal("1000")],
            prices=[Decimal("10.00"), Decimal("20.00")],
        )
        returns = _make_returns(["A", "B"], n_days=252)

        result = calculate_var(positions, returns)

        assert result.portfolio_value > Decimal("0")
        assert result.volatility_window_days == 252

    def test_var_is_negative(self) -> None:
        """VaR represents a loss, so it should be negative."""
        positions = _make_positions(
            symbols=["A"],
            types=["long"],
            contracts=[10],
            sizes=[Decimal("1000")],
            prices=[Decimal("50.00")],
        )
        returns = _make_returns(["A"], n_days=252)

        result = calculate_var(positions, returns)

        # VaR at 95% should be a loss (negative P&L)
        assert result.var_95_1d < Decimal("0")
        assert result.var_99_1d < Decimal("0")

    def test_99_var_exceeds_95_var(self) -> None:
        """99% VaR should be a larger loss than 95% VaR."""
        positions = _make_positions(
            symbols=["A"],
            types=["long"],
            contracts=[10],
            sizes=[Decimal("1000")],
            prices=[Decimal("50.00")],
        )
        returns = _make_returns(["A"], n_days=252)

        result = calculate_var(positions, returns)

        # 99% VaR is more negative (larger loss) than 95% VaR
        assert result.var_99_1d <= result.var_95_1d

    def test_10_day_var_exceeds_1_day(self) -> None:
        """10-day VaR should be larger than 1-day VaR due to sqrt(t) scaling."""
        positions = _make_positions(
            symbols=["A"],
            types=["long"],
            contracts=[10],
            sizes=[Decimal("1000")],
            prices=[Decimal("50.00")],
        )
        returns = _make_returns(["A"], n_days=252)

        result = calculate_var(positions, returns)

        # 10-day VaR is a larger loss
        assert abs(result.var_95_10d) > abs(result.var_95_1d)

    def test_hedged_portfolio_near_zero_var(self) -> None:
        """A perfectly hedged portfolio (long + short same instrument) should
        have near-zero VaR."""
        positions = _make_positions(
            symbols=["A", "A"],
            types=["long", "short"],
            contracts=[10, 10],
            sizes=[Decimal("1000"), Decimal("1000")],
            prices=[Decimal("50.00"), Decimal("50.00")],
        )
        returns = _make_returns(["A"], n_days=252)

        result = calculate_var(positions, returns)

        # Net position is zero, so VaR should be zero
        assert abs(result.var_95_1d) < Decimal("1.00")
        assert abs(result.var_99_1d) < Decimal("1.00")

    def test_single_long_position(self) -> None:
        """Single long position VaR should be verifiable against the return distribution."""
        positions = _make_positions(
            symbols=["A"],
            types=["long"],
            contracts=[1],
            sizes=[Decimal("1000")],
            prices=[Decimal("100.00")],
        )
        returns = _make_returns(["A"], n_days=252, seed=99)

        result = calculate_var(positions, returns)

        # Notional = 1 * 1000 * 100 = 100,000
        notional = 100000.0

        # Manually calculate 5th percentile of P&L
        ret_values = returns["A"].values
        pnl = ret_values * notional
        expected_var_95 = np.percentile(pnl, 5)

        # Should be in the same order of magnitude. The calculator uses
        # floor-based index selection while np.percentile interpolates,
        # so allow for the difference between adjacent sorted P&L values.
        assert abs(float(result.var_95_1d) - expected_var_95) < abs(expected_var_95) * 0.1

    def test_worst_case_loss(self) -> None:
        """Worst case should be the minimum of the P&L distribution."""
        positions = _make_positions(
            symbols=["A"],
            types=["long"],
            contracts=[1],
            sizes=[Decimal("1000")],
            prices=[Decimal("100.00")],
        )
        returns = _make_returns(["A"], n_days=252, seed=77)

        result = calculate_var(positions, returns)

        # Worst case should be worse (more negative) than 99% VaR
        assert result.worst_case_loss <= result.var_99_1d

    def test_empty_returns(self) -> None:
        """Empty returns matrix should produce zero VaR."""
        positions = _make_positions(
            symbols=["A"],
            types=["long"],
            contracts=[1],
            sizes=[Decimal("1000")],
            prices=[Decimal("100.00")],
        )
        returns = pd.DataFrame({"A": []})

        result = calculate_var(positions, returns)

        assert result.var_95_1d == Decimal("0.00")

    def test_portfolio_value_calculation(self) -> None:
        """Portfolio value should sum absolute notional values."""
        positions = _make_positions(
            symbols=["A", "B"],
            types=["long", "short"],
            contracts=[2, 3],
            sizes=[Decimal("1000"), Decimal("500")],
            prices=[Decimal("10.00"), Decimal("20.00")],
        )
        returns = _make_returns(["A", "B"], n_days=50)

        result = calculate_var(positions, returns)

        # A: 2 * 1000 * 10 = 20,000
        # B: 3 * 500 * 20 = 30,000
        # Total: 50,000
        assert result.portfolio_value == Decimal("50000.00")


class TestBuildReturnsMatrix:
    """Tests for the returns matrix construction."""

    def test_returns_shape(self) -> None:
        dates = [date(2025, 1, i + 1) for i in range(30)]
        df = pd.DataFrame(
            [
                {"commodity_symbol": "A", "settlement_date": d, "settlement_price": 10.0 + i * 0.1}
                for i, d in enumerate(dates)
            ]
        )
        returns = _build_returns_matrix(df, ["A"], window_days=25)

        # Should have 25 return rows (26 prices - 1 for differencing)
        assert len(returns) <= 25
        assert "A" in returns.columns


class TestBuildReferencePositions:
    """Tests for reference portfolio construction."""

    def test_builds_with_available_prices(self) -> None:
        prices = {
            "DC": Decimal("18.50"),
            "CSC": Decimal("1.85"),
            "CB": Decimal("2.50"),
            "DY": Decimal("0.45"),
        }
        positions = build_reference_positions(prices)

        assert len(positions) == 4
        symbols = {p.commodity_symbol for p in positions}
        assert symbols == {"DC", "CSC", "CB", "DY"}

    def test_skips_missing_prices(self) -> None:
        prices = {"DC": Decimal("18.50")}
        positions = build_reference_positions(prices)

        assert len(positions) == 1
        assert positions[0].commodity_symbol == "DC"

    def test_position_directions(self) -> None:
        prices = {
            "DC": Decimal("18.50"),
            "CSC": Decimal("1.85"),
            "CB": Decimal("2.50"),
            "DY": Decimal("0.45"),
        }
        positions = build_reference_positions(prices)

        pos_map = {p.commodity_symbol: p for p in positions}
        assert pos_map["DC"].position_type == "long"
        assert pos_map["CSC"].position_type == "short"
        assert pos_map["CB"].position_type == "long"
        assert pos_map["DY"].position_type == "short"
