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
