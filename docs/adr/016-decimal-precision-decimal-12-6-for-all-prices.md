## ADR-016: Decimal Precision - DECIMAL(12,6) for All Prices

**Context:** CME dairy instruments quote at different precisions. Financial calculations must use exact arithmetic, not floating point approximation. We need a project-wide convention for price storage and computation.

**Options Considered:**
- DECIMAL(12,6) - 6 decimal places, max value 999,999.999999
- DECIMAL(10,4) - 4 decimal places, max value 999,999.9999
- NUMERIC (unbounded precision) - PostgreSQL stores exact, no declared scale
- DOUBLE PRECISION (64-bit float) - fast but inexact

**Decision:** DECIMAL(12,6) for all price columns in PostgreSQL. Python `Decimal` type for all in-memory price values.

**Rationale:** CME dairy instruments have varying tick sizes:

| Instrument | Tick Size | Decimal Places Needed |
|-----------|-----------|----------------------|
| Class III Milk (DC) | $0.01/cwt | 2 |
| Class IV Milk (GDK) | $0.01/cwt | 2 |
| Cash-Settled Cheese (CSC) | $0.001/lb | 3 |
| Block Cheese (BLK) | $0.001/lb | 3 |
| Cash-Settled Butter (CB) | $0.0025/lb | 4 |
| Nonfat Dry Milk (GNF) | $0.0025/lb | 4 |
| Dry Whey (DY) | $0.0025/lb | 4 |

DECIMAL(12,6) provides 6 decimal places, comfortably covering the most precise dairy instrument (4 places for Butter) with room for computed values like interpolated curve points that may introduce additional precision. The 12 total digits give a max value of 999,999.999999 - sufficient for any commodity price including precious metals if the architecture extends beyond dairy and energy.

DECIMAL(10,4) would truncate at 4 decimal places, which works for current instruments but leaves no headroom for computed values or future commodities with finer tick sizes. Unbounded NUMERIC avoids the decision but makes storage estimation impossible and can mask precision bugs (a value stored at 20 decimal places suggests something went wrong upstream). DOUBLE PRECISION is fast but introduces floating point representation errors. $2.10 stored as a float becomes 2.0999999999999996 in binary - exactly the kind of bug that erodes trust in a financial platform.

In Python, all price values use `decimal.Decimal`, never `float`. Pydantic strict mode (ADR-007) enforces this at every boundary. The numpy/scipy curve construction operates on float64 arrays for performance (scipy requires it), but results are converted back to Decimal before storage or API response. This float-for-computation, decimal-for-storage boundary is explicitly documented and tested.

**Consequences:**
- All price columns: `DECIMAL(12,6)` in PostgreSQL
- All quantity/volume columns: `BIGINT` (no fractional shares in commodity futures)
- All rate columns (interest rates, yields): `DECIMAL(8,6)` (rates are small numbers with high precision)
- Python Decimal for all price values in Pydantic models and business logic
- Explicit float64 <-> Decimal conversion boundary in curve construction code
- dbt models cast prices explicitly: `CAST(raw_price AS DECIMAL(12,6))`
- Tests verify no floating point leakage across the conversion boundary

**Revisit Trigger:** If a new commodity class requires more than 6 decimal places of precision (unlikely but possible in some forex or crypto contexts), increase scale project-wide.

---

## Decision Summary

| # | Decision | Choice | Key Rationale |
|---|----------|--------|---------------|
| 001 | Package manager | uv | 10-100x faster, modern, single tool |
| 002 | Database | PostgreSQL 16 + TimescaleDB | Single engine, SQL JOINs, time-series optimization |
| 003 | Orchestration + transformation | Dagster + dbt | Dagster for scheduling/ingestion, dbt for all transformations (SQL + Python models) |
| 004 | API framework | FastAPI | Async, Pydantic integration, auto-generated docs |
| 005 | Cache | Redis | Sorted sets for curves, TTL management, sub-ms reads |
| 006 | Interpolation | Cubic spline + arbitrage-free | Industry standard, scipy implementation, C2 continuity |
| 007 | Data models | Pydantic v2 strict mode | Type safety for financial data, zero silent coercion |
| 008 | Schema | Three-layer (staging/market/analytics) | Dagster owns staging writes, dbt owns market + analytics |
| 009 | Testing | pytest + hypothesis + golden files + dbt tests | Property-based tests for math, dbt tests for data quality |
| 010 | Local dev | Docker Compose (5 services) | One-command startup, no cloud dependencies |
| 011 | CI/CD | GitHub Actions (two-stage) | Free for public repos, fast feedback + full validation |
| 012 | Seed data | Source adapter pattern | Same code paths for seed and live, config-based switching |
| 013 | Data model | Commodity-agnostic configuration | New commodities via config, not code changes |
| 014 | Migrations | Alembic | Auto-generates from SQLAlchemy models, clean split with dbt |
| 015 | Logging | structlog (JSON) | Forward-compatible with any observability platform |
| 016 | Decimal precision | DECIMAL(12,6) / Python Decimal | Exact arithmetic, no floating point in financial data |
