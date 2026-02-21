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
