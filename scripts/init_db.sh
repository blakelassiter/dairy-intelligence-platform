#!/usr/bin/env bash
# First-run database setup: create schemas, run migrations, generate and load seed data.
set -euo pipefail

echo "Running Alembic migrations..."
uv run alembic -c alembic/alembic.ini upgrade head

echo "Generating seed data..."
uv run python scripts/generate_seed_data.py

echo "Installing dbt packages..."
uv run dbt deps --project-dir dbt/

echo "Loading dbt seeds..."
uv run dbt seed --project-dir dbt/

echo "Database setup complete."
