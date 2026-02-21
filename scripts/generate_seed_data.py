"""Generate realistic scenario-based settlement data for development and testing.

Produces 18 months (Aug 2024 - Feb 2026) of daily CME dairy futures settlements
for all 7 instruments, 24 contract months each. Embeds four distinct market
regimes that exercise trade signal, dislocation and crush margin logic.

Also generates synthetic USDA dairy production/price data and FRED treasury rates.

Output: one CSV per instrument in data/seed/, plus USDA and FRED files.
All files are clearly labeled as synthetic.
"""

from __future__ import annotations

import csv
import math
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import numpy as np

if TYPE_CHECKING:
    from numpy.random import Generator

SEED_DIR = Path(__file__).parent.parent / "data" / "seed"

COMMENT_HEADER = "# SYNTHETIC DATA - generated for development and testing. Not real market data.\n"

# ---------------------------------------------------------------------------
# Date utilities
# ---------------------------------------------------------------------------

# Major US market holidays (observed dates for 2024-2026)
MARKET_HOLIDAYS: set[date] = {
    # 2024
    date(2024, 1, 1),  # New Year
    date(2024, 1, 15),  # MLK
    date(2024, 2, 19),  # Presidents
    date(2024, 3, 29),  # Good Friday
    date(2024, 5, 27),  # Memorial Day
    date(2024, 6, 19),  # Juneteenth
    date(2024, 7, 4),  # Independence Day
    date(2024, 9, 2),  # Labor Day
    date(2024, 11, 28),  # Thanksgiving
    date(2024, 12, 25),  # Christmas
    # 2025
    date(2025, 1, 1),
    date(2025, 1, 20),
    date(2025, 2, 17),
    date(2025, 4, 18),
    date(2025, 5, 26),
    date(2025, 6, 19),
    date(2025, 7, 4),
    date(2025, 9, 1),
    date(2025, 11, 27),
    date(2025, 12, 25),
    # 2026
    date(2026, 1, 1),
    date(2026, 1, 19),
    date(2026, 2, 16),
}


def generate_trading_days(start: date, end: date) -> list[date]:
    """Generate weekday dates that are not major US market holidays."""
    days: list[date] = []
    current = start
    while current <= end:
        if current.weekday() < 5 and current not in MARKET_HOLIDAYS:
            days.append(current)
        current += timedelta(days=1)
    return days


def get_contract_months(as_of: date, num_months: int = 24) -> list[date]:
    """Get the first day of the next N contract months from as_of date."""
    months: list[date] = []
    year, month = as_of.year, as_of.month
    for _ in range(num_months):
        month += 1
        if month > 12:
            month = 1
            year += 1
        months.append(date(year, month, 1))
    return months


# ---------------------------------------------------------------------------
# Tick rounding
# ---------------------------------------------------------------------------


def round_to_tick(price: float, tick_size: float) -> str:
    """Round a price to the nearest valid tick size. Return as string."""
    ticks = round(price / tick_size)
    result = Decimal(str(ticks)) * Decimal(str(tick_size))
    places = max(2, len(str(tick_size).rstrip("0").split(".")[-1]))
    return f"{result:.{places}f}"


# ---------------------------------------------------------------------------
# Instrument specifications
# ---------------------------------------------------------------------------


class InstrumentSpec(NamedTuple):
    name: str
    tick_size: float
    min_price: float
    max_price: float


INSTRUMENTS: dict[str, InstrumentSpec] = {
    "DC": InstrumentSpec("Class III Milk", 0.01, 16.00, 22.50),
    "GDK": InstrumentSpec("Class IV Milk", 0.01, 18.00, 24.50),
    "CSC": InstrumentSpec("Cash-Settled Cheese", 0.001, 1.58, 2.25),
    "BLK": InstrumentSpec("Block Cheese", 0.001, 1.62, 2.35),
    "CB": InstrumentSpec("Cash-Settled Butter", 0.0025, 2.30, 3.30),
    "GNF": InstrumentSpec("Nonfat Dry Milk", 0.0025, 1.05, 1.45),
    "DY": InstrumentSpec("Dry Whey", 0.0025, 0.30, 0.68),
}

# ---------------------------------------------------------------------------
# Scenario definitions
# ---------------------------------------------------------------------------
# Each scenario defines: date range, starting prices, daily drift, volatility
# and curve slope for each instrument. Transitions overlap for smooth blending.

START_DATE = date(2024, 8, 1)
END_DATE = date(2026, 2, 18)

# Scenario boundary dates (regime is fully active after transition_start + 10 trading days)
SCENARIO_BOUNDARIES = [
    # (start, end) of full regime
    (date(2024, 8, 1), date(2024, 11, 29)),  # S1: Normal contango
    (date(2024, 12, 2), date(2025, 3, 31)),  # S2: Spring flush decline
    (date(2025, 4, 1), date(2025, 8, 29)),  # S3: Cheese rally
    (date(2025, 9, 1), date(2026, 2, 18)),  # S4: Normalization
]

TRANSITION_DAYS = 10  # trading days for blending between regimes


class ScenarioParams(NamedTuple):
    """Per-instrument parameters for a scenario regime."""

    target_price: float  # price level the instrument trends toward
    daily_drift: float  # drift per trading day (added to price)
    volatility: float  # daily std dev as fraction of price
    curve_slope: float  # per-month slope for deferred contracts (positive = contango)
    target_crush_margin: float  # only used for DC/CSC/DY relationship ($/cwt)


# Scenario 1: Normal contango (Aug-Nov 2024)
# Stable, gentle contango, margins around $2.50-3.00
S1: dict[str, ScenarioParams] = {
    "DC": ScenarioParams(19.50, 0.000, 0.008, 0.12, 2.75),
    "CSC": ScenarioParams(1.90, 0.000, 0.009, 0.008, 2.75),
    "DY": ScenarioParams(0.48, 0.000, 0.010, 0.003, 2.75),
    "CB": ScenarioParams(2.80, 0.000, 0.010, 0.010, 0.0),
    "GDK": ScenarioParams(20.50, 0.000, 0.007, 0.10, 0.0),
    "GNF": ScenarioParams(1.22, 0.000, 0.008, 0.005, 0.0),
    "BLK": ScenarioParams(1.94, 0.000, 0.009, 0.008, 0.0),
}

# Scenario 2: Spring flush / price decline (Dec 2024 - Mar 2025)
# DC drops from ~$20 to ~$17, backwardation, margins compress
S2: dict[str, ScenarioParams] = {
    "DC": ScenarioParams(17.00, -0.030, 0.012, -0.15, 1.30),
    "CSC": ScenarioParams(1.72, -0.0015, 0.011, -0.008, 1.30),
    "DY": ScenarioParams(0.40, -0.0008, 0.013, -0.003, 1.30),
    "CB": ScenarioParams(2.55, -0.002, 0.011, -0.008, 0.0),
    "GDK": ScenarioParams(19.00, -0.015, 0.009, -0.10, 0.0),
    "GNF": ScenarioParams(1.14, -0.0006, 0.009, -0.004, 0.0),
    "BLK": ScenarioParams(1.76, -0.0015, 0.011, -0.008, 0.0),
}

# Scenario 3: Supply shock / cheese rally (Apr - Aug 2025)
# CSC and BLK surge, DC lags, margins expand to $4+, block-barrel widens
# Steep contango for cheese, backwardation for milk
S3: dict[str, ScenarioParams] = {
    "DC": ScenarioParams(18.50, 0.010, 0.010, -0.10, 4.20),
    "CSC": ScenarioParams(2.15, 0.0035, 0.013, 0.012, 4.20),
    "DY": ScenarioParams(0.55, 0.0012, 0.014, 0.004, 4.20),
    "CB": ScenarioParams(3.10, 0.003, 0.012, 0.010, 0.0),
    "GDK": ScenarioParams(22.00, 0.015, 0.009, 0.08, 0.0),
    "GNF": ScenarioParams(1.35, 0.001, 0.010, 0.005, 0.0),
    "BLK": ScenarioParams(2.22, 0.0040, 0.013, 0.012, 0.0),
}

# Scenario 4: Normalization with elevated volatility (Sep 2025 - Feb 2026)
# Prices revert toward averages, mixed signals, residual dislocations unwind
S4: dict[str, ScenarioParams] = {
    "DC": ScenarioParams(19.00, -0.005, 0.015, 0.08, 2.25),
    "CSC": ScenarioParams(1.92, -0.0010, 0.016, 0.005, 2.25),
    "DY": ScenarioParams(0.50, 0.0003, 0.017, 0.002, 2.25),
    "CB": ScenarioParams(2.85, -0.001, 0.015, 0.006, 0.0),
    "GDK": ScenarioParams(20.50, -0.008, 0.012, 0.06, 0.0),
    "GNF": ScenarioParams(1.25, 0.0002, 0.012, 0.004, 0.0),
    "BLK": ScenarioParams(1.96, -0.0010, 0.016, 0.005, 0.0),
}

SCENARIOS = [S1, S2, S3, S4]


def _scenario_weight(trading_day_idx: int, trading_days: list[date]) -> list[float]:
    """Return blending weights [w1, w2, w3, w4] for the given trading day.

    During transition periods weights blend linearly over TRANSITION_DAYS.
    """
    d = trading_days[trading_day_idx]
    weights = [0.0, 0.0, 0.0, 0.0]

    for i, (s_start, s_end) in enumerate(SCENARIO_BOUNDARIES):
        if d < s_start or d > s_end:
            continue
        # Check if we are in a transition-in period
        days_into = sum(1 for dd in trading_days if s_start <= dd <= d) - 1
        if days_into < TRANSITION_DAYS and i > 0:
            # Blending in from previous scenario
            blend = days_into / TRANSITION_DAYS
            weights[i] = blend
            weights[i - 1] = 1.0 - blend
        else:
            weights[i] = 1.0
        break
    else:
        # Past last scenario boundary - use scenario 4
        weights[3] = 1.0

    return weights


def _weighted_param(symbol: str, weights: list[float], attr: str) -> float:
    """Get a blended scenario parameter for an instrument."""
    total = 0.0
    for w, scenario in zip(weights, SCENARIOS, strict=True):
        if w > 0:
            total += w * getattr(scenario[symbol], attr)
    return total


# ---------------------------------------------------------------------------
# Price generation engine
# ---------------------------------------------------------------------------


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def generate_cme_settlements() -> None:
    """Generate one CSV per instrument with 18 months of daily settlements."""
    rng: Generator = np.random.default_rng(42)

    trading_days = generate_trading_days(START_DATE, END_DATE)
    n_days = len(trading_days)

    # ----- Generate correlated shocks -----
    symbols = list(INSTRUMENTS.keys())
    n_inst = len(symbols)

    # Correlation matrix
    corr = np.eye(n_inst)
    sym_idx = {s: i for i, s in enumerate(symbols)}

    # Milk-cheese group: DC, CSC, BLK correlate at 0.70
    for a in ["DC", "CSC", "BLK"]:
        for b in ["DC", "CSC", "BLK"]:
            if a != b:
                corr[sym_idx[a], sym_idx[b]] = 0.70

    # DC-DY moderate correlation
    corr[sym_idx["DC"], sym_idx["DY"]] = 0.45
    corr[sym_idx["DY"], sym_idx["DC"]] = 0.45

    # Class IV pair: GDK-CB
    corr[sym_idx["GDK"], sym_idx["CB"]] = 0.60
    corr[sym_idx["CB"], sym_idx["GDK"]] = 0.60

    # GDK-GNF
    corr[sym_idx["GDK"], sym_idx["GNF"]] = 0.55
    corr[sym_idx["GNF"], sym_idx["GDK"]] = 0.55

    # Mild cross-complex correlations
    for a in ["DC", "CSC"]:
        for b in ["GDK", "CB"]:
            corr[sym_idx[a], sym_idx[b]] = 0.35
            corr[sym_idx[b], sym_idx[a]] = 0.35

    chol = np.linalg.cholesky(corr)
    raw_shocks = rng.standard_normal((n_days, n_inst))
    correlated_shocks = raw_shocks @ chol.T

    # ----- Track front-month price per instrument -----
    # Initialize at scenario 1 starting prices
    front_prices: dict[str, float] = {
        "DC": 19.50,
        "CSC": 1.90,
        "DY": 0.48,
        "CB": 2.80,
        "GDK": 20.50,
        "GNF": 1.22,
        "BLK": 1.94,
    }

    # Per-instrument, per-contract-month price state
    all_rows: dict[str, list[dict]] = {s: [] for s in symbols}

    for day_idx, settlement_date in enumerate(trading_days):
        weights = _scenario_weight(day_idx, trading_days)
        contract_months = get_contract_months(settlement_date, 24)

        # --- Step 1: Update DC (anchor) front-month price ---
        dc_drift = _weighted_param("DC", weights, "daily_drift")
        dc_vol = _weighted_param("DC", weights, "volatility")
        dc_shock = float(correlated_shocks[day_idx, sym_idx["DC"]])

        # Mean-revert toward target
        dc_target = _weighted_param("DC", weights, "target_price")
        dc_revert = 0.02 * (dc_target - front_prices["DC"])
        front_prices["DC"] += dc_drift + dc_revert + dc_shock * dc_vol * front_prices["DC"]
        front_prices["DC"] = _clamp(
            front_prices["DC"],
            INSTRUMENTS["DC"].min_price,
            INSTRUMENTS["DC"].max_price,
        )

        # --- Step 2: Derive CSC from crush margin target ---
        target_margin = _weighted_param("DC", weights, "target_crush_margin")
        # Add noise to the margin
        margin_noise = float(rng.normal(0, 0.15))
        actual_margin = target_margin + margin_noise

        # Also apply CSC's own shock for some independence
        csc_shock = float(correlated_shocks[day_idx, sym_idx["CSC"]])
        csc_vol = _weighted_param("CSC", weights, "volatility")
        csc_independent = csc_shock * csc_vol * front_prices["CSC"] * 0.3

        # Target CSC from formula: margin = CSC*10 + DY*5.8 - DC
        # So CSC = (DC + margin - DY*5.8) / 10
        csc_implied = (front_prices["DC"] + actual_margin - front_prices["DY"] * 5.8) / 10.0
        # Blend implied with drift toward scenario target
        csc_target = _weighted_param("CSC", weights, "target_price")
        csc_revert = 0.015 * (csc_target - front_prices["CSC"])
        front_prices["CSC"] = (
            0.6 * csc_implied + 0.4 * front_prices["CSC"] + csc_revert + csc_independent
        )
        front_prices["CSC"] = _clamp(
            front_prices["CSC"],
            INSTRUMENTS["CSC"].min_price,
            INSTRUMENTS["CSC"].max_price,
        )

        # --- Step 3: Derive DY as residual from crush formula ---
        dy_shock = float(correlated_shocks[day_idx, sym_idx["DY"]])
        dy_vol = _weighted_param("DY", weights, "volatility")
        dy_target = _weighted_param("DY", weights, "target_price")
        dy_drift = _weighted_param("DY", weights, "daily_drift")
        dy_revert = 0.02 * (dy_target - front_prices["DY"])
        front_prices["DY"] += dy_drift + dy_revert + dy_shock * dy_vol * front_prices["DY"]
        front_prices["DY"] = _clamp(
            front_prices["DY"],
            INSTRUMENTS["DY"].min_price,
            INSTRUMENTS["DY"].max_price,
        )

        # --- Step 4: BLK = CSC + block-barrel spread ---
        # Spread varies by scenario: tight in S1/S2, wide in S3, moderate in S4
        blk_base_spread = 0.04  # baseline $0.04/lb
        # In scenario 3, widen the spread
        s3_weight = weights[2]
        blk_spread = blk_base_spread + s3_weight * 0.08  # up to $0.12 in S3
        blk_noise = float(rng.normal(0, 0.008))
        front_prices["BLK"] = front_prices["CSC"] + blk_spread + blk_noise
        front_prices["BLK"] = _clamp(
            front_prices["BLK"],
            INSTRUMENTS["BLK"].min_price,
            INSTRUMENTS["BLK"].max_price,
        )

        # --- Step 5: CB and GDK (somewhat independent, correlated to each other) ---
        for sym in ["CB", "GDK"]:
            drift = _weighted_param(sym, weights, "daily_drift")
            vol = _weighted_param(sym, weights, "volatility")
            target = _weighted_param(sym, weights, "target_price")
            shock = float(correlated_shocks[day_idx, sym_idx[sym]])
            revert = 0.02 * (target - front_prices[sym])
            front_prices[sym] += drift + revert + shock * vol * front_prices[sym]
            front_prices[sym] = _clamp(
                front_prices[sym],
                INSTRUMENTS[sym].min_price,
                INSTRUMENTS[sym].max_price,
            )

        # --- Step 6: GNF correlated to GDK ---
        gnf_shock = float(correlated_shocks[day_idx, sym_idx["GNF"]])
        gnf_vol = _weighted_param("GNF", weights, "volatility")
        gnf_target = _weighted_param("GNF", weights, "target_price")
        gnf_drift = _weighted_param("GNF", weights, "daily_drift")
        gnf_revert = 0.02 * (gnf_target - front_prices["GNF"])
        front_prices["GNF"] += gnf_drift + gnf_revert + gnf_shock * gnf_vol * front_prices["GNF"]
        front_prices["GNF"] = _clamp(
            front_prices["GNF"],
            INSTRUMENTS["GNF"].min_price,
            INSTRUMENTS["GNF"].max_price,
        )

        # --- Generate 24 contract months for each instrument ---
        for sym in symbols:
            spec = INSTRUMENTS[sym]
            curve_slope = _weighted_param(sym, weights, "curve_slope")
            front = front_prices[sym]

            for cm_idx, cm in enumerate(contract_months):
                months_out = cm_idx + 1

                # Term structure: curve_slope per month with dampening
                spread = curve_slope * months_out * (1.0 - 0.02 * months_out)

                # Add seasonal hump for dairy (spring flush)
                future_month = cm.month
                seasonal = -0.015 * front * math.cos(2 * math.pi * (future_month - 5) / 12)

                # Deferred months get dampened noise
                damping = max(0.2, 1.0 - months_out * 0.035)
                deferred_noise = float(rng.normal(0, front * 0.003 * damping))

                price = front + spread + seasonal + deferred_noise
                price = _clamp(price, spec.min_price, spec.max_price)
                price_str = round_to_tick(price, spec.tick_size)

                # Volume: front months get more activity
                if months_out <= 3:
                    volume = int(rng.integers(5000, 50000))
                elif months_out <= 6:
                    volume = int(rng.integers(2000, 15000))
                elif months_out <= 12:
                    volume = int(rng.integers(500, 5000))
                else:
                    volume = int(rng.integers(50, 1000))

                # Scale volume by instrument liquidity (DC is most liquid)
                if sym == "DC":
                    volume = int(volume * 1.5)
                elif sym in ("GNF", "DY"):
                    volume = int(volume * 0.4)

                # Open interest: correlated with volume but stickier
                oi = int(volume * float(rng.uniform(2.0, 5.0)))

                all_rows[sym].append(
                    {
                        "settlement_date": settlement_date.isoformat(),
                        "commodity_symbol": sym,
                        "contract_month": cm.strftime("%Y-%m-01"),
                        "settlement_price": price_str,
                        "volume": volume,
                        "open_interest": oi,
                    }
                )

    # ----- Write CSVs -----
    for sym, rows in all_rows.items():
        output = SEED_DIR / f"cme_{sym.lower()}_settlements.csv"
        with open(output, "w", newline="") as f:
            f.write(COMMENT_HEADER)
            writer = csv.DictWriter(
                f,
                fieldnames=[
                    "settlement_date",
                    "commodity_symbol",
                    "contract_month",
                    "settlement_price",
                    "volume",
                    "open_interest",
                ],
            )
            writer.writeheader()
            writer.writerows(rows)

        print(f"  {sym}: {len(rows):,} records -> {output.name}")


# ---------------------------------------------------------------------------
# USDA data generation
# ---------------------------------------------------------------------------


def generate_usda_dairy_production() -> None:
    """Generate monthly milk production by top 5 states for 18 months."""
    rng: Generator = np.random.default_rng(43)

    state_production = {
        "CALIFORNIA": 3_500,
        "WISCONSIN": 2_700,
        "TEXAS": 1_300,
        "IDAHO": 1_400,
        "NEW YORK": 1_250,
    }

    month_name_map = {
        1: "JAN",
        2: "FEB",
        3: "MAR",
        4: "APR",
        5: "MAY",
        6: "JUN",
        7: "JUL",
        8: "AUG",
        9: "SEP",
        10: "OCT",
        11: "NOV",
        12: "DEC",
    }

    rows: list[dict] = []
    # Aug 2024 through Feb 2026
    current = date(2024, 8, 1)
    end = date(2026, 2, 1)
    while current <= end:
        period_name = month_name_map[current.month]
        for state, annual_base in state_production.items():
            monthly_base = annual_base / 12
            seasonal = -0.03 * math.cos(2 * math.pi * (current.month - 5) / 12) * monthly_base * 0.5
            noise = float(rng.normal(0, monthly_base * 0.02))
            production = monthly_base + seasonal + noise
            production_lbs = int(production * 1_000_000)

            rows.append(
                {
                    "commodity_desc": "MILK",
                    "statisticcat_desc": "PRODUCTION",
                    "unit_desc": "LB",
                    "state_name": state,
                    "year": current.year,
                    "freq_desc": "MONTHLY",
                    "reference_period_desc": period_name,
                    "value": f"{production_lbs:,}",
                }
            )

        # Advance to next month
        if current.month == 12:
            current = date(current.year + 1, 1, 1)
        else:
            current = date(current.year, current.month + 1, 1)

    output = SEED_DIR / "usda_dairy_production.csv"
    with open(output, "w", newline="") as f:
        f.write(COMMENT_HEADER)
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"  USDA production: {len(rows)} records -> {output.name}")


def generate_usda_dairy_prices() -> None:
    """Generate monthly dairy prices in USDA format for 18 months."""
    rng: Generator = np.random.default_rng(44)

    commodities = [
        ("MILK", "PRICE RECEIVED", "$ / CWT", 20.0, 2.5),
        ("CHEESE", "PRICE RECEIVED", "$ / LB", 1.85, 0.20),
        ("BUTTER", "PRICE RECEIVED", "$ / LB", 2.80, 0.30),
        ("NONFAT DRY MILK", "PRICE RECEIVED", "$ / LB", 1.20, 0.10),
    ]

    month_name_map = {
        1: "JAN",
        2: "FEB",
        3: "MAR",
        4: "APR",
        5: "MAY",
        6: "JUN",
        7: "JUL",
        8: "AUG",
        9: "SEP",
        10: "OCT",
        11: "NOV",
        12: "DEC",
    }

    rows: list[dict] = []
    current = date(2024, 8, 1)
    end = date(2026, 2, 1)
    while current <= end:
        period_name = month_name_map[current.month]
        for commodity, stat_cat, unit, base, spread in commodities:
            seasonal = -0.03 * math.cos(2 * math.pi * (current.month - 5) / 12) * base * 0.5
            noise = float(rng.normal(0, spread * 0.3))
            price = base + seasonal + noise

            # Inject special values for realism (~5% of records)
            roll = float(rng.random())
            if roll < 0.02:
                value = "(D)"
            elif roll < 0.04:
                value = "(NA)"
            elif roll < 0.05:
                value = "(S)"
            else:
                value = f"{price:.2f}"

            rows.append(
                {
                    "commodity_desc": commodity,
                    "statisticcat_desc": stat_cat,
                    "unit_desc": unit,
                    "state_name": "US TOTAL",
                    "year": current.year,
                    "freq_desc": "MONTHLY",
                    "reference_period_desc": period_name,
                    "value": value,
                }
            )

        if current.month == 12:
            current = date(current.year + 1, 1, 1)
        else:
            current = date(current.year, current.month + 1, 1)

    output = SEED_DIR / "usda_dairy_prices.csv"
    with open(output, "w", newline="") as f:
        f.write(COMMENT_HEADER)
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"  USDA prices: {len(rows)} records -> {output.name}")


# ---------------------------------------------------------------------------
# FRED treasury rates
# ---------------------------------------------------------------------------

TREASURY_SERIES = {
    "DGS3MO": 5.25,
    "DGS1": 4.80,
    "DGS2": 4.50,
    "DGS5": 4.20,
    "DGS10": 4.10,
}


def generate_fred_rates() -> None:
    """Generate daily treasury rate data for 18 months."""
    rng: Generator = np.random.default_rng(45)

    trading_days = generate_trading_days(START_DATE, END_DATE)

    rows: list[dict] = []
    rate_state = dict(TREASURY_SERIES)

    for obs_date in trading_days:
        for series_id in TREASURY_SERIES:
            change = float(rng.normal(0, 0.02))
            rate_state[series_id] = max(0.01, rate_state[series_id] + change)
            rows.append(
                {
                    "series_id": series_id,
                    "observation_date": obs_date.isoformat(),
                    "value": f"{rate_state[series_id]:.2f}",
                }
            )

    output = SEED_DIR / "fred_treasury_rates.csv"
    with open(output, "w", newline="") as f:
        f.write(COMMENT_HEADER)
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"  FRED rates: {len(rows)} records -> {output.name}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    SEED_DIR.mkdir(parents=True, exist_ok=True)

    print("Generating CME settlement data (Aug 2024 - Feb 2026):")
    generate_cme_settlements()

    print("\nGenerating USDA data:")
    generate_usda_dairy_production()
    generate_usda_dairy_prices()

    print("\nGenerating FRED data:")
    generate_fred_rates()

    print(f"\nAll seed data written to {SEED_DIR}/")


if __name__ == "__main__":
    main()
