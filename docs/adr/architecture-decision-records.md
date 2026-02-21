# Dairy Intelligence Platform - Architecture Decision Records

Each ADR follows the format: Context, Options Considered, Decision, Rationale, Consequences, Revisit Trigger.

---

## ADR-001: Python Package Manager - uv

**Context:** Python dependency management has historically been a pain point. The project needs fast, reproducible installs across local dev, CI and Docker builds.

**Options Considered:**
- pip + requirements.txt (traditional, universal)
- poetry (lockfile, virtual env management, popular in 2021-2023)
- uv (Rust-based, drop-in pip replacement, 10-100x faster)

**Decision:** uv

**Rationale:** uv resolves and installs dependencies an order of magnitude faster than pip or poetry. It handles virtual environment creation, lockfiles (uv.lock) and Python version management in a single tool. For a portfolio piece in 2026, uv signals awareness of modern Python tooling. It's backed by Astral (the ruff team) and has reached production stability. Poetry's resolver is notoriously slow and its PEP 517 build backend has compatibility issues with some scientific packages (numpy, scipy). pip works but lacks a lockfile without pip-tools as a second tool.

**Consequences:**
- pyproject.toml as the single source of truth for dependencies
- uv.lock committed to repo for reproducible builds
- Docker builds use `uv pip install` for fast layer caching
- CI uses `uv sync` for deterministic environments
- Contributors who don't have uv can still use `pip install -e .` as fallback (pyproject.toml is PEP 621 compliant)

**Revisit Trigger:** Never - this is a one-way door that only gets better as uv matures.

---

## ADR-002: Database - PostgreSQL 16 with TimescaleDB Extension

**Context:** The platform stores time-series settlement data (daily prices across 24 contract months for 7+ dairy instruments), USDA report data (monthly/weekly), derived forward curves and analytical results. Query patterns are predominantly time-range scans with aggregation, but we also need relational JOINs between market data and metadata (contract specs, commodity definitions).

**Options Considered:**
- PostgreSQL + TimescaleDB (single engine, SQL, time-series optimized)
- InfluxDB (purpose-built TSDB, fastest writes, own query language)
- QuestDB (column-oriented TSDB, SQL-compatible, extreme ingestion speed)
- PostgreSQL alone (no extension, manual partitioning)

**Decision:** PostgreSQL 16 + TimescaleDB

**Rationale:** The core argument is operational simplicity. TimescaleDB gives us hypertable auto-partitioning, continuous aggregates and time-series-optimized compression while remaining a standard PostgreSQL database. We get full SQL, standard tooling (psql, pgAdmin, Alembic), one backup strategy and one connection pool configuration. The alternative - running a dedicated TSDB alongside PostgreSQL - means two database engines to operate, two query languages to know and no ability to JOIN time-series data with relational metadata in a single query.

At POC scale (hundreds of daily settlement records, not millions of ticks per second), TimescaleDB's write performance is more than sufficient. The ingestion volume for this project - 7 dairy instruments x 24 contract months x 1 settlement per day = ~168 rows/day for futures, plus USDA data - is trivial for any database. The architecture win is in query patterns: time_bucket aggregations, continuous aggregates for pre-computed analytics and chunk-level compression for historical data.

InfluxDB would give faster raw writes but we'd lose SQL and JOINs. QuestDB is impressive for tick data but has a smaller ecosystem. Plain PostgreSQL works but forces manual partition management and lacks the built-in time-series functions.

**Consequences:**
- Docker Compose runs `timescale/timescaledb:latest-pg16` image
- Alembic for schema migrations on tables dbt doesn't own (see ADR-008)
- Hypertables for settlement time series, regular tables for reference data
- Continuous aggregates for pre-computed rollups (weekly, monthly)
- Compression policies on chunks older than 30 days

**Revisit Trigger:** If the project evolves to ingest real-time tick data at >100K events/second, evaluate QuestDB as a dedicated tick store feeding into TimescaleDB for analytical queries.

---

## ADR-003: Orchestration and Transformation - Dagster + dbt (REVISED)

**Context:** The pipeline has multiple data sources (USDA NASS, CME settlements, FRED, EIA) with different update schedules (daily, weekly, monthly), plus derived computations (forward curve construction, crush margin calculation) that depend on upstream data freshness. Transformation logic needs to be accessible to future data engineers without requiring deep knowledge of the orchestration framework.

**Options Considered:**

*For orchestration:*
- Dagster (asset-based, Python-native, software-defined assets)
- Apache Airflow (task-based, industry standard, massive ecosystem)
- Prefect (task-based, modern Python, cloud-native)

*For transformation:*
- dbt (SQL + Python models, large community, built-in testing/docs)
- All transformations in Dagster Python assets
- Custom Python scripts called by orchestrator

**Decision:** Dagster for orchestration and external API ingestion. dbt for all transformations from staging forward, including Python models for numerical computation.

**Rationale:** This splits responsibilities along a clean boundary:

**Dagster** answers "when does stuff happen and where does raw data come from." It manages schedules aligned to data source publication calendars, handles API authentication and retry logic, writes raw data to the staging schema and triggers dbt runs. Dagster's asset-based model gives us lineage visualization and observability across the full pipeline. The `dagster-dbt` integration surfaces every dbt model as a Dagster asset in the same lineage graph.

**dbt** answers "what happens to the data once it's landed." All transformations from staging -> market -> analytics are dbt models. SQL models handle tabular work (type coercion, special value parsing, normalization, joins, aggregations). Python models handle numerical computation that can't express in SQL (scipy cubic spline interpolation, arbitrage-free constraint enforcement). Both model types appear in the same dbt lineage, use the same ref() system and benefit from dbt's testing and documentation framework.

Why this split matters for hiring: a future data engineer who knows dbt (large talent pool) can build new transformations, add data quality tests and extend the analytics layer without touching Dagster. They work in SQL and Python within the dbt project. Dagster knowledge is only needed for adding new external data sources or changing orchestration schedules - a smaller, more specialized concern.

The alternative - all transformations in Dagster Python assets - works technically but couples transformation logic to the orchestration framework. Every data change requires Dagster knowledge. dbt's community, documentation ecosystem and testing framework are too valuable to leave on the table.

**Consequences:**
- dagster, dagster-dbt and dbt-postgres in dependencies
- Dagster resources handle external API clients, database connections, Redis
- Dagster assets for: raw data ingestion (staging writes), dbt run triggering, cache warming
- dbt project in `dbt/` directory with models organized by schema layer
- dbt SQL models for staging -> market transformations
- dbt Python models for curve construction and numerical analytics
- dbt tests for data quality (schema tests, custom data tests, freshness)
- dbt docs generate produces browsable documentation
- Dagit UI shows both Dagster assets and dbt models in unified lineage

**Revisit Trigger:** If dbt Python model execution becomes a bottleneck (unlikely at POC scale but possible with large historical backfills), evaluate moving heavy computation to a dedicated Dagster asset that writes results for dbt to reference.

---

## ADR-004: API Framework - FastAPI

**Context:** The platform needs a REST API to serve forward curve data, settlement histories, crush margins and analytical results. Consumers include the Streamlit dashboard, potential external clients and Jupyter notebooks for analysis.

**Options Considered:**
- FastAPI (Python, async-native, auto-generated OpenAPI docs)
- Flask (Python, synchronous, mature ecosystem)
- Django REST Framework (Python, batteries-included, heavy)
- Spring Boot (Java/Kotlin - what Cameron Smart uses at Vadar Alpha)

**Decision:** FastAPI

**Rationale:** FastAPI is the natural choice for a Python data platform. It's async-native (important for serving data while pipeline tasks run), generates OpenAPI/Swagger docs automatically (interview demo value) and integrates directly with Pydantic for request/response validation. Type hints in FastAPI route handlers become the API contract - no separate schema definition needed.

The Pydantic integration is particularly important for financial data. Settlement prices, curve points and margin calculations all have precise type and range constraints. Pydantic's strict mode catches type coercion bugs at the API boundary rather than letting invalid data propagate to downstream calculations.

Flask would work but requires more manual setup for async, docs and validation. Django is too heavy for a focused API. Spring Boot is what Vadar Alpha's platform engineer uses but the POC is a Python project demonstrating data architecture skills, not a Java application.

**Consequences:**
- Async route handlers for non-blocking data serving
- Pydantic models for all request/response schemas (strict mode)
- Auto-generated OpenAPI docs at /docs (Swagger UI) and /redoc
- Dependency injection for database sessions and Redis connections
- Response caching middleware backed by Redis
- Health check and readiness endpoints for Docker Compose orchestration

**Revisit Trigger:** If the API layer needs to integrate directly with Spring Boot services, evaluate a shared API gateway pattern rather than rewriting in Java.

---

## ADR-005: Caching - Redis

**Context:** The sub-100ms query latency target for curve data requires a caching layer between the API and the database. Forward curves are computed on a schedule (daily after settlement data arrives) and served many times before the next update.

**Options Considered:**
- Redis (dedicated cache, sorted sets, TTL management, pub/sub)
- Application-level cache (in-memory dict, functools.lru_cache)
- Memcached (simple key-value, no data structures)
- No cache (optimize PostgreSQL queries directly)

**Decision:** Redis

**Rationale:** Redis sorted sets are a natural data structure for forward curves. A forward curve is an ordered set of (delivery_date, price) pairs - exactly what a sorted set stores. The score is the delivery date (as epoch), the member is the serialized price point. Range queries by date are O(log(N) + M) which easily hits sub-millisecond for 24 contract months.

Beyond sorted sets, Redis provides TTL-based expiration (curves automatically invalidate when new settlements arrive), pub/sub for cache invalidation signals and atomic operations for updating entire curves without serving partial data.

Application-level caching (lru_cache) works for single-process deployments but doesn't share state across API worker processes. Memcached lacks sorted sets and TTL granularity. Skipping the cache entirely means every API request hits TimescaleDB - fine at POC traffic levels but doesn't demonstrate production architecture.

**Consequences:**
- Redis runs as a Docker Compose service
- Forward curves stored as sorted sets: key = `curve:{commodity}:{as_of_date}`
- Latest curve pointer: `curve:{commodity}:latest` -> as_of_date
- TTL set to match data source update frequency (24h for daily settlements)
- Cache warming on pipeline completion (Dagster sensor triggers cache update)
- API reads from Redis first, falls back to TimescaleDB on cache miss
- Sub-100ms latency validated with response timing middleware

**Revisit Trigger:** If cache hit rates drop below 90% or memory usage becomes problematic, evaluate whether continuous aggregates in TimescaleDB can serve the latency target without Redis.

---

## ADR-006: Forward Curve Interpolation - Cubic Spline with Arbitrage-Free Constraints

**Context:** Forward curve construction takes discrete settlement prices for specific contract months and interpolates a continuous curve. The interpolation method affects both the visual smoothness of the curve and the financial validity of interpolated prices.

**Options Considered:**
- Linear interpolation (simple, no overshooting, but creates angular curves)
- Cubic spline - natural boundary conditions (smooth, standard in quant finance)
- Cubic spline - not-a-knot boundary conditions (alternative smoothness)
- Monotone piecewise cubic Hermite (PCHIP - preserves monotonicity)
- Nelson-Siegel / Svensson parametric models (standard for yield curves)

**Decision:** Cubic spline with natural boundary conditions, post-hoc arbitrage-free adjustment

**Rationale:** Cubic spline interpolation is the industry standard for forward curves in commodities. scipy.interpolate.CubicSpline with bc_type='natural' produces C2-continuous curves (continuous second derivative) which look professional and avoid the angular artifacts of linear interpolation.

The arbitrage-free constraint is applied as a post-processing step rather than built into the interpolation. For storable commodities, the no-arbitrage condition is: F(t) <= S * e^((r+u-y)*t) where r = risk-free rate, u = storage cost and y = convenience yield. We enforce this by clamping interpolated values that violate the bound. This is simpler and more transparent than constrained optimization approaches.

Linear interpolation is too crude for a portfolio piece. PCHIP preserves monotonicity (useful when the curve shouldn't oscillate between knots) and should be available as an alternative. Nelson-Siegel is designed for yield curves (interest rates) and doesn't map well to commodity term structures without modification.

**Consequences:**
- scipy.interpolate.CubicSpline as the primary interpolation engine
- PCHIP available as alternative via configuration
- Arbitrage-free enforcement as a separate validation step (not baked into interpolation)
- Curve metadata includes: interpolation method, constraint violations detected, data points used
- Jupyter notebook demonstrates visual comparison of interpolation methods
- Tests validate arbitrage-free property on constructed curves
- Implemented as a dbt Python model that reads from market.settlements and writes to analytics.forward_curves

**Revisit Trigger:** If the curve exhibits unrealistic oscillation between knot points (common with sparse data), switch to PCHIP as default. If Vadar Alpha's team uses a different approach (likely, given Pounds' quant background), adapt to match.

---

## ADR-007: Data Models - Pydantic Strict Mode Throughout

**Context:** Financial data pipelines have zero tolerance for silent type coercion. A settlement price stored as a string instead of a Decimal, or a date parsed as a datetime, can produce incorrect forward curves and margin calculations.

**Options Considered:**
- Pydantic v2 strict mode (validates types at boundaries, fast Rust core)
- dataclasses + manual validation (standard library, no dependencies)
- attrs (lightweight, fast, flexible)
- No formal models (dicts throughout)

**Decision:** Pydantic v2 with strict mode for all external data boundaries

**Rationale:** Pydantic is already a FastAPI dependency so it adds no new weight. Strict mode rejects implicit type coercion: if a field is typed as `Decimal`, passing a float raises a validation error rather than silently converting. For financial data this is the right default. The USDA API returns prices as comma-formatted strings ("2,640,000,000") - Pydantic validators handle the parsing explicitly rather than relying on implicit behavior.

Beyond type safety, Pydantic models serve as living documentation of data contracts. A `SettlementPrice` model that requires `commodity: CommodityEnum`, `contract_month: date`, `price: Decimal`, `volume: int` is both a validation layer and a schema definition that anyone reviewing the code can read.

Pydantic v2's Rust-based core is ~5-20x faster than v1, eliminating the historical performance concern.

**Consequences:**
- Pydantic BaseModel subclasses for all external data: API responses, USDA records, CME settlements
- Strict mode enabled: `model_config = ConfigDict(strict=True)`
- Decimal type for all prices and financial quantities (never float)
- Custom validators for USDA special values ((D), (Z), (NA), (S))
- Settings management via pydantic-settings (reads .env files, validates config)
- SQLAlchemy models separate from Pydantic models, with explicit mapping functions
- Serialization to/from Redis using Pydantic's .model_dump_json() / .model_validate_json()

**Revisit Trigger:** None - Pydantic strict mode is pure upside for this use case.

---

## ADR-008: Schema Architecture - Three-Layer Separation with dbt Ownership (REVISED)

**Context:** The database needs to cleanly separate raw ingested data from validated market data from derived analytics. This separation enables independent evolution of each layer, clear data lineage and safe reprocessing (re-derive analytics without re-ingesting).

**Options Considered:**
- Single schema, table prefixes (staging_*, market_*, analytics_*)
- Separate PostgreSQL schemas within one database
- Separate databases per layer
- dbt-style layer naming (raw, staging, marts)

**Decision:** Separate PostgreSQL schemas within one database, with clear ownership boundaries between Dagster and dbt.

**Rationale:** PostgreSQL schemas provide logical isolation with zero operational overhead. Unlike separate databases, schemas within one database support cross-schema JOINs (needed for analytics that combine market data with reference data), share a single connection pool and use one set of credentials.

Four schemas map to four pipeline stages:

1. **staging** - Raw ingestion landing zone. JSONB columns preserving source format exactly as received. No type coercion, no normalization. Dagster writes here, dbt reads from here. This is the audit trail. If a dbt model bug corrupts market data, rerun dbt from staging without re-fetching from external APIs.

2. **market** - Validated, typed, normalized market data. Settlement prices as DECIMAL(12,6), dates as DATE, enumerated commodity types. dbt SQL models own this layer. Hypertables for time-series data. This is the "source of truth" layer.

3. **analytics** - Derived computations. Forward curves (Dagster asset via scipy), crush margins (dbt SQL), basis calculations (dbt SQL), anomaly flags (dbt SQL). Everything in this schema can be recomputed by running `dbt build` plus the forward curves asset.

4. **signals** - Decision intelligence outputs. Trade signals (dbt SQL), dislocations (dbt SQL), portfolio VaR (Dagster asset via numpy). This schema contains actionable recommendations derived from analytics. dbt models reference analytics tables; the VaR calculator is a Dagster asset because it requires matrix math (covariance, historical simulation).

**Ownership boundaries:**

| Schema | Written By | Read By | Migration Tool |
|--------|-----------|---------|---------------|
| staging | Dagster (raw API ingestion) | dbt (as source) | Alembic |
| market | dbt SQL models | dbt, FastAPI, Streamlit | dbt (manages its own tables) |
| analytics | dbt SQL models + Dagster (forward curves) | FastAPI, Streamlit, Jupyter, signals models | dbt + Dagster |
| signals | dbt SQL models + Dagster (VaR calculator) | FastAPI, Streamlit | dbt + Alembic (portfolio_var table) |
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

## ADR-009: Testing Strategy for Financial Calculations

**Context:** Forward curve construction and margin calculations are the core value of the project. Bugs in financial math are not acceptable in a portfolio piece targeting a quant-founded company.

**Options Considered:**
- pytest only (unit tests, integration tests)
- pytest + hypothesis (property-based testing)
- pytest + golden file testing (snapshot comparison)
- Manual validation against known values

**Decision:** pytest with property-based testing (hypothesis) for financial calculations, golden file tests for curve outputs and integration tests for the full pipeline

**Rationale:** Three testing layers, each catching different bug classes:

1. **Unit tests with hypothesis** for the curve engine. Property-based tests generate random settlement data and verify invariants: interpolated curve is continuous, monotonicity constraints hold where expected, arbitrage-free bounds are never violated, crush margin equals the sum of its components. This catches edge cases that hand-written test cases miss.

2. **Golden file tests** for curve outputs. Given a fixed set of settlement inputs (stored as fixtures), the constructed curve must produce exactly the same output every time. Store expected outputs as JSON files in tests/golden/. Any change in curve output requires explicit approval (updating the golden file). This catches accidental regressions in numerical code.

3. **Integration tests** for the full pipeline. Docker Compose spins up TimescaleDB and Redis, Dagster runs the pipeline against seed data, the API serves the results. Validate end-to-end: seed data in -> curve data out -> API response matches expected shape and values.

4. **dbt tests** for data quality. Schema tests (not null, unique, accepted_values) on every model. Custom data tests for business rules (settlement prices within expected ranges, no duplicate contract months, crush margin components sum correctly). Freshness tests on staging sources.

**Consequences:**
- pytest as the test runner with pytest-asyncio for FastAPI tests
- hypothesis for property-based tests on curve construction and margin math
- tests/fixtures/ for seed data and golden output files
- tests/integration/ for Docker-dependent tests (skipped in CI if no Docker)
- dbt/tests/ for data quality tests
- pytest-cov with minimum 80% coverage target on core modules (curve engine, data models)
- Pre-commit hook runs unit tests; CI runs full suite including integration and dbt tests

**Revisit Trigger:** None - this is the minimum viable testing strategy for financial code.

---

## ADR-010: Docker Compose Service Topology

**Context:** The project must start with a single `docker-compose up` command. All services (database, cache, orchestrator, API, dashboard) need to work together locally without cloud dependencies.

**Decision:** Five-service Docker Compose configuration

```
Services:
  timescaledb:    timescale/timescaledb:latest-pg16 (port 5432)
  redis:          redis:7-alpine (port 6379)
  dagster:        custom image (Python + dagster + dbt, port 3000)
  api:            custom image (Python + FastAPI, port 8000)
  dashboard:      custom image (Python + Streamlit, port 8501)
```

**Rationale:**
- TimescaleDB and Redis are off-the-shelf images, no customization needed
- Dagster, API and dashboard share a base Python image with uv-installed dependencies
- Multi-stage Docker builds: build stage installs dependencies, runtime stage copies only what's needed
- dbt runs within the Dagster service (triggered as part of pipeline execution)
- Shared volume for seed data loading on first startup
- Health checks on all services for proper startup ordering
- `.env.example` with all required variables documented

**Consequences:**
- docker-compose.yml at repo root
- Dockerfile.python as shared base for Python services
- init-db.sh script for first-run schema creation and seed data loading
- Dagster uses its own PostgreSQL database (separate from market data) or SQLite for simplicity
- API waits for TimescaleDB and Redis health checks before starting
- Dashboard waits for API health check
- Total local resource footprint: ~2GB RAM, manageable on a modern laptop

**Revisit Trigger:** If the service count grows beyond what Docker Compose handles cleanly (10+ services), evaluate Kubernetes with Tilt or Skaffold for local dev.

---

## ADR-011: CI/CD - GitHub Actions

**Context:** Public GitHub repo needs automated testing, linting and build validation on every push and PR.

**Decision:** GitHub Actions with a two-stage pipeline

**Stage 1 - Fast feedback (runs on every push):**
- ruff check and ruff format --check (linting, formatting)
- mypy (type checking)
- pytest unit tests (no Docker required, uses mocks/fixtures)
- dbt compile (validates dbt SQL without running it)
- ~2 minutes

**Stage 2 - Full validation (runs on PR to main):**
- Docker Compose up (TimescaleDB, Redis)
- Seed data loading
- dbt build + dbt test (full transformation and data quality validation)
- Integration tests (pipeline run, API tests, curve validation)
- Coverage report
- ~5-8 minutes

**Rationale:** GitHub Actions is free for public repos with generous compute limits. Two-stage design gives fast feedback on every commit without burning CI minutes on Docker-heavy integration tests for WIP branches.

**Consequences:**
- .github/workflows/ci.yml
- Docker layer caching via actions/cache for faster builds
- uv cache via actions/cache for faster dependency installs
- Secrets for API keys (USDA_NASS_KEY, FRED_API_KEY) stored in GitHub Secrets
- Integration tests can run against seed data without live API access
- Badge in README showing build status

**Revisit Trigger:** None.

---

## ADR-012: Seed Data Strategy

**Context:** Seed data exists for CI and offline development. Live CME DataMine pipeline is the primary path for a running system. Both must work through the same code paths.

**Decision:** Source adapter pattern with configuration-based switching

**Rationale:** Each data source (CME, USDA, FRED) has an adapter interface:

```python
class SettlementSource(Protocol):
    async def fetch_settlements(self, commodity: str, date: date) -> list[Settlement]: ...

class CMEDataMineSource:     # Live - fetches from CME DataMine
class USDANASSSource:        # Live - fetches from USDA API
class SeedFileSource:        # Offline - reads from CSV fixtures
```

Configuration determines which adapter runs:
```
# .env
DATA_SOURCE_MODE=live   # or "seed"
```

Dagster assets accept the source as a resource, injected by Dagster's resource system. Same asset code, different data source. Seed data lands in the same staging tables, and the same dbt models transform it identically. Tests always use seed sources. Local dev can use either. CI uses seed.

Seed data is realistic but clearly labeled synthetic. Generated by a script in `scripts/generate_seed_data.py` that produces settlement curves with proper term structure, seasonality and inter-instrument correlations. The generator itself is worth reviewing - it demonstrates domain understanding.

**Consequences:**
- data/seed/ directory with CSV fixtures
- scripts/generate_seed_data.py for regenerating fixtures
- Dagster resources configured per environment
- Integration tests validate both seed and live paths (live tests skipped without API keys)
- README documents both paths clearly

**Revisit Trigger:** None - this is standard practice.

---

## ADR-013: Commodity-Agnostic Data Model

**Context:** Design goal #1 is a commodity-agnostic architecture that ships with dairy as reference implementation. The data model must accommodate different commodity classes without schema changes.

**Decision:** Commodity configuration as data, not code

**Rationale:** Each commodity class is defined by a configuration record, not a hardcoded class:

```python
@dataclass
class CommoditySpec:
    symbol: str              # "DC" for Class III Milk
    name: str                # "Class III Milk"
    asset_class: str         # "dairy", "energy", "metals"
    exchange: str            # "CME"
    contract_size: Decimal   # 200000 (lbs)
    price_unit: str          # "$/cwt"
    tick_size: Decimal       # 0.01
    contract_months: int     # 24
    settlement_type: str     # "cash" or "physical"
    source_config: dict      # API-specific parameters
```

Database tables use `commodity_symbol` as a partition/filter key, not separate tables per commodity. Adding energy futures means adding configuration records and a new source adapter for EIA data - no schema migration, no code changes to the curve engine.

The periodic table from the whitepaper maps directly: each element (RM, BF, PR, CI, CIII, Bl, M3, etc.) becomes a CommoditySpec record with relationships encoded as metadata.

**Consequences:**
- commodity_specs reference table managed by Alembic (seed migration)
- All settlement, curve and analytics tables include commodity_symbol column
- Curve engine is parameterized by CommoditySpec, not hardcoded to dairy
- dbt models use commodity_symbol as a filter/partition key
- EIA energy data uses same pipeline infrastructure, different source adapter
- README demonstrates adding a new commodity in <20 lines of configuration

**Revisit Trigger:** If commodity classes have fundamentally different curve construction requirements (e.g., electricity with hourly granularity vs. dairy with monthly), evaluate a strategy pattern for the curve engine.

---

## ADR-014: Schema Migrations - Alembic

**Context:** The staging schema and reference tables need versioned, reversible migrations. dbt manages its own tables in market and analytics schemas, but staging tables and reference data (commodity_specs, data source configuration) need explicit migration management.

**Options Considered:**
- Alembic (SQLAlchemy's migration tool, Python-native, auto-generates from models)
- Flyway (Java-based, plain SQL migration files, widely used in JVM shops)
- Raw SQL scripts with manual version tracking
- Django migrations (requires Django ORM, heavy dependency for non-Django project)

**Decision:** Alembic

**Rationale:** Alembic is the natural complement to SQLAlchemy, which we already use for staging table definitions and Dagster's database interactions. It auto-generates migration scripts by diffing SQLAlchemy model definitions against the current database state - you change the model, run `alembic revision --autogenerate` and it produces the ALTER TABLE statements. Both upgrade and downgrade paths are generated, enabling safe rollbacks.

Flyway is solid but Java-based. In a Python project, adding a JVM dependency for migrations is unnecessary friction. Flyway also requires hand-written SQL for every migration rather than auto-generating from model definitions. Raw SQL scripts work at small scale but lose version tracking, dependency ordering and rollback capability as the schema grows.

**Ownership boundary with dbt:** Alembic owns the staging schema and any reference/config tables. dbt owns market and analytics schemas through its own materialization. This is a clean split - Alembic manages tables that Dagster writes to, dbt manages tables that dbt creates. No conflicts.

**Consequences:**
- alembic/ directory at project root with env.py and versions/
- SQLAlchemy models in src/models/ define staging tables and reference tables
- `alembic revision --autogenerate` for new migrations
- `alembic upgrade head` runs as part of Docker Compose startup (init-db.sh)
- Seed data for reference tables (commodity_specs) loaded via a data migration
- Downgrade support for safe rollback of failed migrations
- CI validates that migrations are in sync with models (`alembic check`)

**Revisit Trigger:** None - Alembic is standard for SQLAlchemy projects.

---

## ADR-015: Logging - structlog with JSON Output

**Context:** The pipeline, API and orchestrator all need structured logging that supports current debugging needs and future observability infrastructure.

**Options Considered:**
- Python built-in `logging` module (standard library, unstructured text by default)
- structlog (structured JSON output, context binding, processor pipeline)
- loguru (developer-friendly, colorized output, simple API)

**Decision:** structlog

**Rationale:** The deciding factor is forward compatibility with observability platforms. structlog outputs JSON by default. Every log line is a machine-parseable JSON object with timestamp, level, event name and arbitrary context fields. This format is directly ingestable - with zero reformatting - by every serious observability tool: Grafana Loki, Datadog, AWS CloudWatch Logs Insights, ELK stack, Splunk.

If this POC becomes a Vadar Alpha production system (or if you want to demo observability in the interview), adding Grafana + Loki is a configuration change, not a logging rewrite. The logs are already in the right format.

structlog's context binding is particularly valuable for pipeline work. You bind commodity, pipeline stage and run ID once at the top of a pipeline execution, and every subsequent log line in that context automatically includes those fields:

```python
log = structlog.get_logger().bind(commodity="DC", run_id="2026-02-16-001")
log.info("settlements_fetched", count=24)
log.info("curve_constructed", points=365, method="cubic_spline")
# Both lines include commodity and run_id automatically
```

Python's built-in logging can output JSON with additional configuration (python-json-logger or custom formatters), but it requires more setup and the context binding pattern is manual. loguru has great developer UX with colorized terminal output but its format is optimized for human readability, not machine parsing. It can output JSON via a custom sink but that's working against the grain of the tool.

structlog handles both use cases natively: JSON for production/CI, colorized human-readable output for local development, switched by a single configuration flag.

**Consequences:**
- structlog in dependencies
- Shared logging configuration in src/core/logging.py
- JSON output in Docker/CI environments, colorized console output in local dev
- Context binding at pipeline entry points (commodity, run_id, source)
- Request ID binding in FastAPI middleware for API call tracing
- Log levels: DEBUG for data details, INFO for pipeline events, WARNING for data quality issues, ERROR for failures
- Compatible with future Grafana Loki, Datadog or CloudWatch integration without changes

**Revisit Trigger:** None. If observability tooling is added later, structlog logs work immediately.

---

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
| 008 | Schema | Four-layer (staging/market/analytics/signals) | Dagster owns staging writes, dbt owns market + analytics + signals, Dagster writes VaR |
| 009 | Testing | pytest + hypothesis + golden files + dbt tests | Property-based tests for math, dbt tests for data quality |
| 010 | Local dev | Docker Compose (5 services) | One-command startup, no cloud dependencies |
| 011 | CI/CD | GitHub Actions (two-stage) | Free for public repos, fast feedback + full validation |
| 012 | Seed data | Source adapter pattern | Same code paths for seed and live, config-based switching |
| 013 | Data model | Commodity-agnostic configuration | New commodities via config, not code changes |
| 014 | Migrations | Alembic | Auto-generates from SQLAlchemy models, clean split with dbt |
| 015 | Logging | structlog (JSON) | Forward-compatible with any observability platform |
| 016 | Decimal precision | DECIMAL(12,6) / Python Decimal | Exact arithmetic, no floating point in financial data |
