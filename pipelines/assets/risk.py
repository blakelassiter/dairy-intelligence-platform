"""Dagster asset for portfolio VaR calculation.

Reads daily settlement prices, constructs a returns matrix and computes
Value-at-Risk for the reference dairy processor portfolio. Results are
written to the signals.portfolio_var table.
"""

import json
from decimal import Decimal

import pandas as pd
import structlog
from dagster import AssetExecutionContext, Output, asset
from sqlalchemy import text

from pipelines.resources import DatabaseResource
from src.risk.var_calculator import (
    VOLATILITY_WINDOW_DAYS,
    _build_returns_matrix,
    build_reference_positions,
    calculate_var,
)

logger = structlog.get_logger(__name__)


@asset(
    group_name="risk",
    deps=["forward_curves"],
    description="Calculate portfolio Value-at-Risk using historical simulation",
)
def var_calculator(
    context: AssetExecutionContext,
    database: DatabaseResource,
) -> Output[None]:
    """Compute VaR for the reference dairy processor portfolio.

    Reads front-month settlement prices for portfolio instruments,
    builds daily return series and runs historical simulation VaR.
    Writes results to signals.portfolio_var.
    """
    session = database.get_session()

    try:
        # Ensure signals schema exists (Alembic should have created it)
        session.execute(text("CREATE SCHEMA IF NOT EXISTS signals"))
        session.commit()

        # Get front-month prices for each commodity per settlement date
        portfolio_symbols = ["DC", "CSC", "CB", "DY"]
        placeholders = ", ".join(f"'{s}'" for s in portfolio_symbols)

        rows = session.execute(
            text(f"""
                WITH front_month AS (
                    SELECT
                        commodity_symbol,
                        settlement_date,
                        settlement_price,
                        ROW_NUMBER() OVER (
                            PARTITION BY commodity_symbol, settlement_date
                            ORDER BY contract_month ASC
                        ) AS rn
                    FROM market.mkt_daily_settlements
                    WHERE commodity_symbol IN ({placeholders})
                      AND contract_month >= settlement_date
                      AND is_price_valid = true
                )
                SELECT commodity_symbol, settlement_date, settlement_price
                FROM front_month
                WHERE rn = 1
                ORDER BY settlement_date, commodity_symbol
            """)
        ).fetchall()

        if not rows:
            context.log.warning("No settlement data found for VaR calculation")
            return Output(
                None,
                metadata={"status": "no_data", "positions": 0},
            )

        settlements_df = pd.DataFrame(
            rows, columns=["commodity_symbol", "settlement_date", "settlement_price"]
        )
        settlements_df["settlement_price"] = settlements_df["settlement_price"].astype(float)

        # Build returns matrix
        returns = _build_returns_matrix(settlements_df, portfolio_symbols, VOLATILITY_WINDOW_DAYS)

        if returns.empty or len(returns) < 10:
            context.log.warning(f"Insufficient return data: {len(returns)} days (need at least 10)")
            return Output(
                None,
                metadata={"status": "insufficient_data", "days": len(returns)},
            )

        # Get latest front-month prices for position sizing
        latest_prices: dict[str, Decimal] = {}
        for symbol in portfolio_symbols:
            latest = (
                settlements_df[settlements_df["commodity_symbol"] == symbol]
                .sort_values("settlement_date")
                .tail(1)
            )
            if not latest.empty:
                latest_prices[symbol] = Decimal(str(round(latest.iloc[0]["settlement_price"], 6)))

        # Build reference portfolio with current prices
        positions = build_reference_positions(latest_prices)

        if not positions:
            context.log.warning("Could not build reference portfolio - no prices available")
            return Output(
                None,
                metadata={"status": "no_positions"},
            )

        # Calculate VaR
        var_result = calculate_var(positions, returns)

        # Write to signals.portfolio_var
        positions_json = json.dumps([p.model_dump(mode="json") for p in var_result.positions])

        session.execute(
            text("""
                INSERT INTO signals.portfolio_var (
                    calculation_date, portfolio_value, var_95_1d, var_99_1d,
                    var_95_10d, total_exposure, worst_case_loss,
                    volatility_window_days, positions
                ) VALUES (
                    :calculation_date, :portfolio_value, :var_95_1d, :var_99_1d,
                    :var_95_10d, :total_exposure, :worst_case_loss,
                    :volatility_window_days, CAST(:positions AS jsonb)
                )
            """),
            {
                "calculation_date": str(var_result.calculation_date),
                "portfolio_value": str(var_result.portfolio_value),
                "var_95_1d": str(var_result.var_95_1d),
                "var_99_1d": str(var_result.var_99_1d),
                "var_95_10d": str(var_result.var_95_10d),
                "total_exposure": str(var_result.total_exposure),
                "worst_case_loss": str(var_result.worst_case_loss),
                "volatility_window_days": var_result.volatility_window_days,
                "positions": positions_json,
            },
        )
        session.commit()

        context.log.info(
            f"VaR calculation complete: "
            f"portfolio_value=${var_result.portfolio_value}, "
            f"var_95_1d=${var_result.var_95_1d}, "
            f"var_99_1d=${var_result.var_99_1d}"
        )

        return Output(
            None,
            metadata={
                "calculation_date": str(var_result.calculation_date),
                "portfolio_value": float(var_result.portfolio_value),
                "var_95_1d": float(var_result.var_95_1d),
                "var_99_1d": float(var_result.var_99_1d),
                "var_95_10d": float(var_result.var_95_10d),
                "total_exposure": float(var_result.total_exposure),
                "positions_count": len(var_result.positions),
                "volatility_window_days": var_result.volatility_window_days,
            },
        )

    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
