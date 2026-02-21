"""Historical simulation Value-at-Risk calculator.

Computes portfolio VaR using historical daily returns and position weights.
Supports multiple confidence levels and holding periods.
"""

import math
from datetime import date
from decimal import Decimal
from typing import Any

import numpy as np
import pandas as pd

from src.models.pydantic.signals import PortfolioPosition, VaRResult

# Reference portfolio for a typical dairy processor
REFERENCE_PORTFOLIO: list[dict[str, Any]] = [
    {
        "commodity_symbol": "DC",
        "position_type": "long",
        "contracts": 10,
        "contract_size": Decimal("200000"),
    },
    {
        "commodity_symbol": "CSC",
        "position_type": "short",
        "contracts": 5,
        "contract_size": Decimal("20000"),
    },
    {
        "commodity_symbol": "CB",
        "position_type": "long",
        "contracts": 3,
        "contract_size": Decimal("20000"),
    },
    {
        "commodity_symbol": "DY",
        "position_type": "short",
        "contracts": 2,
        "contract_size": Decimal("44000"),
    },
]

VOLATILITY_WINDOW_DAYS = 252


def _build_returns_matrix(
    settlements_df: pd.DataFrame,
    symbols: list[str],
    window_days: int = VOLATILITY_WINDOW_DAYS,
) -> pd.DataFrame:
    """Build a matrix of daily log returns from settlement prices.

    Args:
        settlements_df: DataFrame with columns [commodity_symbol, settlement_date,
            settlement_price]. Should contain front-month prices per commodity per day.
        symbols: List of commodity symbols to include.
        window_days: Number of trading days to include.

    Returns:
        DataFrame indexed by settlement_date with one column per commodity symbol,
        values are daily log returns.
    """
    # Pivot to get price matrix: date x commodity
    prices = settlements_df[settlements_df["commodity_symbol"].isin(symbols)].copy()
    price_matrix = prices.pivot_table(
        index="settlement_date",
        columns="commodity_symbol",
        values="settlement_price",
        aggfunc="first",
    )

    # Sort by date and take the most recent window
    price_matrix = price_matrix.sort_index().tail(window_days + 1)

    # Calculate log returns
    returns = np.log(price_matrix / price_matrix.shift(1)).dropna()

    return returns


def calculate_var(
    positions: list[PortfolioPosition],
    returns_matrix: pd.DataFrame,
    confidence_levels: list[float] | None = None,
    holding_periods: list[int] | None = None,
) -> VaRResult:
    """Calculate portfolio Value-at-Risk using historical simulation.

    Args:
        positions: List of portfolio positions with commodity, direction,
            contracts and entry price.
        returns_matrix: Daily log returns DataFrame with commodity symbols as columns.
        confidence_levels: VaR confidence levels (default [0.95, 0.99]).
        holding_periods: Holding periods in days (default [1, 10]).

    Returns:
        VaRResult with VaR at each confidence level and holding period.
    """
    if confidence_levels is None:
        confidence_levels = [0.95, 0.99]
    if holding_periods is None:
        holding_periods = [1, 10]

    # Build position weights vector
    symbols = list(returns_matrix.columns)
    position_values: dict[str, float] = {}

    for pos in positions:
        symbol = pos.commodity_symbol
        if symbol not in symbols:
            continue
        notional = float(pos.contracts) * float(pos.contract_size) * float(pos.entry_price)
        sign = 1.0 if pos.position_type == "long" else -1.0
        position_values[symbol] = position_values.get(symbol, 0.0) + (sign * notional)

    # Total portfolio value (absolute sum of positions)
    total_portfolio_value = sum(abs(v) for v in position_values.values())
    if total_portfolio_value == 0:
        return _zero_var_result(positions)

    # Portfolio weights vector (aligned to returns columns)
    weights = np.array([position_values.get(s, 0.0) for s in symbols])

    # Historical portfolio returns: daily P&L as fraction of portfolio
    returns_array = returns_matrix[symbols].values
    if len(returns_array) == 0:
        return _zero_var_result(positions)

    portfolio_daily_pnl = returns_array @ weights

    # Sort P&L for percentile calculation
    sorted_pnl = np.sort(portfolio_daily_pnl)

    # VaR at confidence levels (1-day)
    n = len(sorted_pnl)
    var_results: dict[str, float] = {}

    for cl in confidence_levels:
        idx = int(np.floor((1 - cl) * n))
        idx = max(0, min(idx, n - 1))
        var_1d = sorted_pnl[idx]
        var_results[f"var_{int(cl * 100)}_1d"] = var_1d

    # Scale to longer holding periods using sqrt(t) approximation
    for hp in holding_periods:
        if hp == 1:
            continue
        for cl in confidence_levels:
            key_1d = f"var_{int(cl * 100)}_1d"
            var_results[f"var_{int(cl * 100)}_{hp}d"] = var_results[key_1d] * math.sqrt(hp)

    # Worst-case historical loss
    worst_case = sorted_pnl[0] if n > 0 else 0.0

    # Total exposure: gross notional of unhedged positions
    gross_long = sum(v for v in position_values.values() if v > 0)
    gross_short = sum(abs(v) for v in position_values.values() if v < 0)
    total_exposure = abs(gross_long - gross_short)

    return VaRResult(
        calculation_date=date.today(),
        portfolio_value=Decimal(str(round(total_portfolio_value, 2))),
        var_95_1d=Decimal(str(round(var_results.get("var_95_1d", 0.0), 2))),
        var_99_1d=Decimal(str(round(var_results.get("var_99_1d", 0.0), 2))),
        var_95_10d=Decimal(str(round(var_results.get("var_95_10d", 0.0), 2))),
        total_exposure=Decimal(str(round(total_exposure, 2))),
        positions=positions,
        worst_case_loss=Decimal(str(round(worst_case, 2))),
        volatility_window_days=len(returns_matrix),
    )


def _zero_var_result(positions: list[PortfolioPosition]) -> VaRResult:
    """Return a zero-valued VaR result when portfolio has no value."""
    zero = Decimal("0.00")
    return VaRResult(
        calculation_date=date.today(),
        portfolio_value=zero,
        var_95_1d=zero,
        var_99_1d=zero,
        var_95_10d=zero,
        total_exposure=zero,
        positions=positions,
        worst_case_loss=zero,
        volatility_window_days=0,
    )


def build_reference_positions(
    current_prices: dict[str, Decimal],
) -> list[PortfolioPosition]:
    """Build the reference dairy processor portfolio with current market prices.

    Args:
        current_prices: Dict mapping commodity symbol to current front-month price.

    Returns:
        List of PortfolioPosition for the reference portfolio.
    """
    positions: list[PortfolioPosition] = []
    for spec in REFERENCE_PORTFOLIO:
        symbol = spec["commodity_symbol"]
        price = current_prices.get(symbol)
        if price is None:
            continue
        positions.append(
            PortfolioPosition(
                commodity_symbol=symbol,
                position_type=spec["position_type"],
                contracts=spec["contracts"],
                contract_size=spec["contract_size"],
                entry_price=price,
            )
        )
    return positions
