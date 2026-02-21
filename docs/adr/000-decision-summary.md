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
