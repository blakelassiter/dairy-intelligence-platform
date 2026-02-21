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
