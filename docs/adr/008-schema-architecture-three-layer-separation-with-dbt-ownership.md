## ADR-008: Schema Architecture - Three-Layer Separation with dbt Ownership (REVISED)

**Context:** The database needs to cleanly separate raw ingested data from validated market data from derived analytics. This separation enables independent evolution of each layer, clear data lineage and safe reprocessing (re-derive analytics without re-ingesting).

**Options Considered:**
- Single schema, table prefixes (staging_*, market_*, analytics_*)
- Separate PostgreSQL schemas within one database
- Separate databases per layer
- dbt-style layer naming (raw, staging, marts)

**Decision:** Separate PostgreSQL schemas within one database, with clear ownership boundaries between Dagster and dbt.

**Rationale:** PostgreSQL schemas provide logical isolation with zero operational overhead. Unlike separate databases, schemas within one database support cross-schema JOINs (needed for analytics that combine market data with reference data), share a single connection pool and use one set of credentials.

Three schemas map to three pipeline stages:

1. **staging** - Raw ingestion landing zone. JSONB columns preserving source format exactly as received. No type coercion, no normalization. Dagster writes here, dbt reads from here. This is the audit trail. If a dbt model bug corrupts market data, rerun dbt from staging without re-fetching from external APIs.

2. **market** - Validated, typed, normalized market data. Settlement prices as DECIMAL(12,6), dates as DATE, enumerated commodity types. dbt SQL models own this layer. Hypertables for time-series data. This is the "source of truth" layer.

3. **analytics** - Derived computations. Forward curves (dbt Python models via scipy), crush margins (dbt SQL), basis calculations (dbt SQL), anomaly flags (dbt SQL). Everything in this schema can be recomputed by running `dbt build`. Drop and recreate during reprocessing without data loss.

**Ownership boundaries:**

| Schema | Written By | Read By | Migration Tool |
|--------|-----------|---------|---------------|
| staging | Dagster (raw API ingestion) | dbt (as source) | Alembic |
| market | dbt SQL models | dbt, FastAPI, Streamlit | dbt (manages its own tables) |
| analytics | dbt SQL + Python models | FastAPI, Streamlit, Jupyter | dbt (manages its own tables) |
| reference tables (commodity_specs, etc.) | Alembic seed migration | dbt, Dagster, FastAPI | Alembic |

Alembic manages staging tables and reference/config tables that dbt doesn't own. dbt manages market and analytics tables through its own materialization strategy. This avoids conflicts between two migration tools trying to own the same tables.

**Consequences:**
- Alembic migrations for staging schema and reference tables
- dbt models for market and analytics schemas
- dbt sources defined in `dbt/models/staging/sources.yml` pointing at Dagster-managed staging tables
- Clear contract: Dagster guarantees staging tables exist and contain fresh JSONB. dbt guarantees market and analytics tables are derived correctly.
- `dbt build` reprocesses everything from staging forward
- `dbt test` validates data quality across all layers

**Revisit Trigger:** If multi-tenant isolation becomes a requirement, evaluate schema-per-tenant for client data while keeping market and analytics shared.

---
