# Dairy Intelligence Platform

A decision intelligence platform for dairy commodity markets. Ingests real-time data from 9 government and market sources, constructs interpolated forward curves using cubic spline and PCHIP methods, generates trade signals using a 5-condition model and produces actionable Decision Briefs for dairy procurement and risk management.

![CI](https://github.com/blakelassiter/dairy-intelligence-platform/actions/workflows/ci.yml/badge.svg)

## Architecture

```mermaid
graph LR
    subgraph Sources
        CME[CME DataMine]
        USDA[USDA NASS]
        FRED[FRED API]
        EIA[EIA API]
        CFTC[CFTC COT]
    end

    subgraph Orchestration
        DA[Dagster Assets]
    end

    subgraph Storage
        PG[(TimescaleDB)]
    end

    subgraph Transformation
        DBT[dbt Models]
    end

    subgraph Serving
        RC[(Redis Cache)]
        API[FastAPI]
    end

    subgraph Visualization
        ST[Streamlit Dashboard]
    end

    CME --> DA
    USDA --> DA
    FRED --> DA
    EIA --> DA
    CFTC --> DA
    DA -->|raw JSONB| PG
    PG -->|staging| DBT
    DBT -->|market + analytics + signals| PG
    PG --> API
    DBT -.->|cache warming| RC
    RC -->|sub-ms reads| API
    API --> ST
```

## Quick Start

```bash
git clone https://github.com/blakelassiter/dairy-intelligence-platform.git
cd dairy-intelligence-platform
cp .env.example .env
# Add API keys for live data (optional - seed data works out of the box)
make setup
make up
```

Services:
- **Dagster UI:** http://localhost:3001
- **API docs:** http://localhost:8001/docs
- **Dashboard:** http://localhost:8501

## Dashboard

### Decision Brief

Market snapshot with live settlement prices, intelligence summary and recommended actions.

![Decision Brief](docs/images/decision-brief.jpeg)

### Forward Curves

Cubic spline interpolation of the Class III milk forward curve across 13 contract months.

![Forward Curves](docs/images/forward-curves.jpeg)

### Crush Margins

Front-month dairy processing margin with component price overlay.

![Crush Margins](docs/images/crush-margins.jpeg)

### Trade Signals

5-condition rule-based BUY/WAIT/SELL recommendations with confidence scores.

![Trade Signals](docs/images/trade-signals.jpeg)

### Seasonality

Current prices vs historical monthly averages with z-score deviation metrics.

![Seasonality](docs/images/seasonality.jpeg)

### Model Comparison

3-way backtest comparing signal accuracy across model variants at 1, 5 and 20-day horizons.

![Model Comparison](docs/images/model-comparison.jpeg)

## Features

### Forward Curves
Forward curve construction using cubic spline and PCHIP interpolation across 24 contract months for 7 dairy instruments. 6,426 curves (2.4M interpolated points) built across both methods with sub-millisecond Redis-cached reads.

### Crush Margins
Milk crush margin tracking: (cheese yield + whey yield) - milk cost. Filters to the front-month contract for a clean daily time series with selectable time ranges (90 days, 12 months or all history).

### Seasonal Patterns
Current prices compared against historical seasonal averages with deviation detection.

### Feed Cost Analysis
Tracks corn, soybean and soybean meal prices as dairy feed cost indicators. Computes a composite monthly feed cost per cow, classifies cost regimes (elevated, normal, depressed) against trailing averages and provides a leading indicator for milk price movements.

### Cold Storage Inventory
Monitors USDA cold storage reports for butter and cheese inventory levels. Calculates month-over-month and year-over-year changes, compares current stocks against seasonal averages and detects multi-month inventory trends (building, drawing, stable). Rising cheese inventory precedes price drops while falling inventory precedes rallies.

### NDPSR Spot Prices, FMMO Class Prices and Basis
Ingests USDA AMS DataMart NDPSR weekly spot prices (butter, block cheese, barrel cheese, dry whey, NFDM) and monthly FMMO Class III/IV milk prices. These are the official USDA benchmark prices that CME dairy futures settle against. Maps all 7 products to CME symbols, calculates rolling averages and computes real spot-vs-futures basis for the entire dairy complex.

### Data Quality
Anomaly detection via z-score flagging, settlement price validation, freshness checks on all data sources.

## Decision Intelligence

Beyond market data and curves, the platform generates actionable signals:

### Institutional Positioning
CFTC Commitments of Traders data reveals how commercial hedgers (producers, processors), managed money (hedge funds) and other traders are positioned in dairy futures. Calculates historical percentiles, flags extreme positioning and generates contrarian signals when managed money and commercials are at opposite extremes.

### Trade Signals
Rule-based BUY/WAIT/SELL recommendations combining curve shape analysis, seasonal positioning, margin trends, cross-market drivers and institutional positioning across the dairy complex. Displays both active and expired signals with status tracking and signal date history.

Each signal includes a confidence score, human-readable rationale and expiry window.

**Cross-Market Intelligence** - Quantifies lead-lag relationships between feed costs, cold storage inventory and spot prices to identify drivers of dairy futures movements. Pearson correlations at 0-4 month offsets produce directional bias and plain-English intelligence summaries.

**Dislocation Scanner** - Monitors price relationships between related instruments (cheese-to-milk, butter-to-milk, block-to-barrel) and flags when spreads deviate beyond 2 standard deviations from historical norms. Each alert estimates the dollar value of acting on the dislocation.

**Portfolio Risk (VaR)** - Historical simulation Value-at-Risk for a reference dairy processor portfolio (Long 10 DC, Short 5 CSC, Long 3 CB, Short 2 DY). Calculates 1-day and 10-day VaR at 95% and 99% confidence levels using 252-day return history. The risk dashboard displays portfolio composition and position-level exposure breakdown.

**Product Pricing** - Calculates cost-based selling prices for dairy products (cheddar, butter, NFDM, dry whey) using forward curve data and configurable margin targets. Includes quote validity windows that shorten when markets are volatile, plus a what-if calculator for scenario analysis.

**Model Comparison and Backtesting** - Three-way backtest comparing signal model variants (3-condition base, 4-condition with market drivers, 5-condition with COT positioning) against actual price movements at 1, 5 and 20 trading day horizons. Measures hit rates, confidence calibration and marginal improvement from each intelligence layer to quantify whether upstream indicators (feed costs, cold storage, spot prices, institutional positioning) improve signal quality.

## Adding a New Commodity

The platform is commodity-agnostic by design. Adding energy futures required a source adapter (~100 lines), a staging model (~15 lines) and two config entries. No changes to the curve construction, API or dashboard.

1. Create a source adapter implementing the fetch protocol:

```python
# src/sources/eia/client.py
class EIAClient:
    async def fetch_energy_prices(
        self, symbol: str, start_date: date, end_date: date
    ) -> list[EIAEnergyObservation]: ...
```

2. Add an Alembic migration for the staging table and commodity specs
3. Add a dbt source and staging model (~15 lines of SQL)
4. Register a Dagster asset and resource

See `src/sources/eia/` for the complete energy adapter implementation.

## Tech Stack

Python 3.12+, PostgreSQL 16 + TimescaleDB, Redis 7, FastAPI, Dagster, dbt, Streamlit, Docker Compose

## Architecture Decisions

Key technical decisions are documented as ADRs in `docs/adr/`. Notable decisions:

- [ADR-006: Cubic spline interpolation with arbitrage-free constraints](docs/adr/006-forward-curve-interpolation-cubic-spline-with-arbitrage-free-constraints.md)
- [ADR-008: Four-layer schema separation](docs/adr/008-schema-architecture-three-layer-separation-with-dbt-ownership.md)
- [ADR-013: Commodity-agnostic data model](docs/adr/013-commodity-agnostic-data-model.md)

## Data Sources

- **CME Group:** daily settlement prices for dairy futures via Yahoo Finance (6 of 7 instruments live, BLK on seed data). 24 months forward.
- **USDA NASS:** milk production, dairy product prices, cold storage inventories
- **USDA AMS DataMart:** NDPSR weekly spot prices (5 products) and FMMO monthly class prices (Class III, Class IV)
- **FRED:** treasury yield curves for risk-free rate, dairy PPI, feed cost commodity prices (corn, soybeans, soybean meal)
- **EIA:** WTI crude oil and Henry Hub natural gas spot prices (extensibility proof)
- **CFTC:** Commitments of Traders disaggregated report for dairy futures positioning (weekly, no API key required)

This product uses the NASS API and AMS DataMart API but is not endorsed or certified by USDA.

## Testing

```bash
make test          # Unit tests
make test-all      # Full suite with coverage
make dbt-test      # dbt data quality tests
```

456 tests across four layers: unit tests with Hypothesis property-based testing, golden file regression tests, dbt data quality tests and integration tests against live services.

## Local Development

For a detailed walkthrough from clone to running dashboard, see [`docs/local-setup.md`](docs/local-setup.md).

Common targets:

```bash
make setup          # First-time: start db, migrate, seed, compile dbt
make up             # Start all services (Dagster, API, Dashboard)
make test           # Unit tests
make test-all       # Full suite with coverage (456 tests)
make lint           # Lint and format check
make dbt-build      # Run dbt transformations
make dagster-dev    # Dagster dev server on :3000
make api-dev        # FastAPI dev server on :8000
make dashboard-dev  # Streamlit dev server on :8501
```

## License

MIT
