.PHONY: up down setup test test-all test-live lint format seed migrate dbt-build dbt-test dbt-docs dagster-dev api-dev dashboard-dev help

up:                     ## Start all services
	docker compose up -d

down:                   ## Stop all services
	docker compose down

setup:                  ## First-time setup: start db/redis, migrate, seed, dbt compile
	docker compose up -d timescaledb redis
	@echo "Waiting for services to be healthy..."
	@sleep 5
	uv run alembic -c alembic/alembic.ini upgrade head
	uv run python scripts/generate_seed_data.py
	uv run dbt deps --project-dir dbt/ --profiles-dir dbt/
	uv run dbt seed --project-dir dbt/ --profiles-dir dbt/
	uv run dbt compile --project-dir dbt/ --profiles-dir dbt/

test:                   ## Run unit tests
	uv run pytest tests/unit -v

test-all:               ## Run all tests including integration
	uv run pytest tests/ -v --cov=src --cov-report=term-missing

test-live:              ## Run live API integration tests (requires API keys)
	uv run pytest -m live -v

lint:                   ## Lint and format check
	uv run ruff check src/ pipelines/ tests/
	uv run ruff format --check src/ pipelines/ tests/

format:                 ## Auto-format code
	uv run ruff format src/ pipelines/ tests/

seed:                   ## Generate seed data
	uv run python scripts/generate_seed_data.py

migrate:                ## Run Alembic migrations
	uv run alembic -c alembic/alembic.ini upgrade head

dbt-build:              ## Run dbt transformations
	uv run dbt build --project-dir dbt/ --profiles-dir dbt/

dbt-test:               ## Run dbt tests
	uv run dbt test --project-dir dbt/ --profiles-dir dbt/

dbt-docs:               ## Generate and serve dbt docs
	uv run dbt docs generate --project-dir dbt/ --profiles-dir dbt/
	uv run dbt docs serve --project-dir dbt/ --profiles-dir dbt/

dagster-dev:            ## Launch Dagit dev server
	uv run python -m dagster dev -f pipelines/definitions.py

api-dev:                ## Launch FastAPI dev server
	uv run python -m uvicorn src.api.app:create_app --factory --reload --port 8000

dashboard-dev:          ## Launch Streamlit dev server
	uv run python -m streamlit run dashboard/Decision_Brief.py

help:                   ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'
