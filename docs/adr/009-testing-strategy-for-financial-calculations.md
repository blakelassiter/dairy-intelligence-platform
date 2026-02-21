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
