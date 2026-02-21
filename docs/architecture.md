# Architecture Overview

## System Purpose

The Dairy Intelligence Platform is a data platform for constructing and serving arbitrage-free forward curves from futures settlement data. It ships with a dairy futures reference implementation covering 7 CME instruments across 24 contract months, with an energy adapter (WTI Crude Oil, Henry Hub Natural Gas) proving the commodity-agnostic design.

The system ingests settlement data from multiple external sources, transforms it through a three-layer schema architecture, constructs interpolated forward curves and serves them through a cached REST API.

## Data Flow

```
External APIs --> Dagster --> staging (raw JSONB) --> dbt --> market (typed) --> dbt --> analytics (derived)
                                                                                          |
                                                                              cache warming --> Redis
                                                                                                  |
                                                                              FastAPI <------------|
                                                                                |
                                                                           Streamlit
```

### 1. Ingestion (Dagster)

Dagster assets handle all external data fetching. Each source has a dedicated adapter implementing a Protocol interface, with a seed implementation for offline development and CI:

- **CME settlements:** daily futures prices for 7 dairy instruments
- **USDA NASS:** milk production, dairy prices, cold storage
- **FRED:** treasury yields for risk-free rate calculations
- **EIA:** energy spot prices (WTI Crude, Henry Hub)

Raw data lands in the `staging` schema as JSONB columns, preserving the exact source format. No type coercion happens at ingestion. If a dbt transformation bug corrupts downstream data, rerun `dbt build` from staging without re-fetching from external APIs.

Configuration switches between seed and live sources via `DATA_SOURCE_MODE=seed|live`. Both paths use identical code from staging forward.

### 2. Transformation (dbt)

dbt owns all transformations from staging forward. Models are organized into three schema layers:

**staging** (views) - Extract typed columns from raw JSONB. These are thin SQL views that cast JSONB fields to proper types (dates, decimals, integers). One staging model per source table.

**market** (tables) - Validated, normalized market data. Settlement prices as DECIMAL(12,6), proper date types, enumerated commodities. This is the "source of truth" layer. Includes daily settlements, treasury rates, USDA prices and production data.

**analytics** (tables) - Derived computations. Forward curves (via scipy cubic spline interpolation in a dbt Python model), crush margins, basis calculations, seasonality metrics and anomaly flags. Everything in this schema is reproducible by running `dbt build`.

dbt tests enforce data quality at each layer: not-null constraints, uniqueness, value range checks and custom business logic tests (e.g., crush margin components must sum correctly).

### 3. Curve Construction

The curve construction module takes discrete settlement prices for specific contract months and interpolates a continuous curve using `scipy.interpolate.CubicSpline` with natural boundary conditions (C2 continuity). An arbitrage-free constraint is applied as a post-processing step, clamping interpolated values that violate the no-arbitrage bound.

The engine is parameterized by commodity specification, not hardcoded to dairy. Adding a new commodity requires a configuration entry, not code changes to the interpolation logic.

### 4. Caching and Serving

After curve construction, a Dagster asset warms the Redis cache with the latest curves. Forward curves are stored as sorted sets keyed by `curve:{commodity}:{as_of_date}`. The API reads from Redis first (sub-millisecond latency) and falls back to a direct database query on cache miss.

FastAPI serves 10 routes covering curves, settlements, margins, analytics and health checks. All responses use Pydantic strict mode with Decimal precision for financial data. The `X-Cache` header indicates HIT or MISS on curve requests, and `X-Response-Time-Ms` tracks per-request latency.

### 5. Visualization

A Streamlit dashboard consumes the FastAPI endpoints and renders 5 interactive pages: forward curves, historical comparison, crush margins, seasonality analysis and data quality monitoring. All charts use Plotly for interactive visualization.

## Schema Architecture

The three-layer schema separation is the core architectural decision (see [ADR-008](adr/008-schema-architecture-three-layer-separation-with-dbt-ownership.md)):

| Schema | Written By | Read By | Migration Tool |
|--------|-----------|---------|---------------|
| staging | Dagster | dbt (as source) | Alembic |
| market | dbt | dbt, FastAPI, Streamlit | dbt |
| analytics | dbt | FastAPI, Streamlit, Jupyter | dbt |
| reference tables | Alembic seed migration | dbt, Dagster, FastAPI | Alembic |

This split avoids conflicts between migration tools. Alembic manages tables that Dagster writes to. dbt manages tables that dbt creates.

## Testing Strategy

Four testing layers catch different bug classes (see [ADR-009](adr/009-testing-strategy-for-financial-calculations.md)):

1. **Unit tests with hypothesis** - Property-based tests generate random settlement data and verify invariants: curve continuity, monotonicity constraints, arbitrage-free bounds, margin component sums
2. **Golden file tests** - Fixed inputs produce identical outputs every time. Curve output changes require explicit golden file updates.
3. **dbt tests** - Schema tests (not null, unique, accepted values) and custom data tests (positive prices, ordered dates, margin consistency)
4. **Integration tests** - End-to-end validation against real TimescaleDB and Redis: seed data in, curve data out, API response shapes match expectations

## Key Design Decisions

Detailed rationale for each decision is documented in individual ADRs in `docs/adr/`:

- [ADR-002: PostgreSQL + TimescaleDB](adr/002-database-postgresql-16-with-timescaledb-extension.md) for single-engine simplicity
- [ADR-003: Dagster + dbt](adr/003-orchestration-and-transformation-dagster-dbt.md) for clean orchestration/transformation split
- [ADR-006: Cubic spline interpolation](adr/006-forward-curve-interpolation-cubic-spline-with-arbitrage-free-constraints.md) with arbitrage-free constraints
- [ADR-007: Pydantic strict mode](adr/007-data-models-pydantic-strict-mode-throughout.md) for financial data type safety
- [ADR-013: Commodity-agnostic design](adr/013-commodity-agnostic-data-model.md) via configuration, not code
- [ADR-016: DECIMAL(12,6)](adr/016-decimal-precision-decimal-12-6-for-all-prices.md) for exact arithmetic
