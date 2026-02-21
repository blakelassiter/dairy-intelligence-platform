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
