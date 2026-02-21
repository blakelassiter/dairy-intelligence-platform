# Local Setup Guide

Step-by-step instructions for running the Dairy Intelligence Platform from a fresh clone. Every command in this guide has been tested against the current codebase.

## Prerequisites

Install the following before proceeding:

- **Python 3.12+** (3.13 recommended)
- **uv** (Python package manager): `curl -LsSf https://astral.sh/uv/install.sh | sh`
- **Docker Desktop** with Docker Compose v2
- **Git**

Verify your tools:

```bash
python3 --version   # 3.12 or higher
uv --version        # 0.5+
docker --version    # 24+
docker compose version  # v2+
```

## 1. Clone and Install Dependencies

```bash
git clone https://github.com/blakelassiter/dairy-intelligence-platform.git
cd dairy-intelligence-platform
uv sync --all-extras
```

`uv sync --all-extras` installs both runtime and dev dependencies into a local `.venv/` directory.

## 2. Configure Environment

Copy the example environment file and add your API keys:

```bash
cp .env.example .env
```

Edit `.env` to set your API keys for live data. All keys are optional: the platform falls back to seed data when a key is missing.

```
# Required for live USDA data
USDA_NASS_API_KEY=your_key_here

# Required for live FRED data
FRED_API_KEY=your_key_here

# Required for live EIA data
EIA_API_KEY=your_key_here

# Global source mode (live or seed)
DATA_SOURCE_MODE=live
```

If you skip this step, everything runs against seed data with no external API calls.

## 3. Start Infrastructure

Start TimescaleDB (PostgreSQL 16) and Redis:

```bash
docker compose up -d timescaledb redis
```

Wait for health checks to pass:

```bash
docker compose ps
```

Both services should show `healthy` status. This typically takes 5-10 seconds.

**Verify database connectivity:**

```bash
docker exec dairy_intel_db psql -U dairy_intel -c "SELECT version();"
```

## 4. Run Database Migrations

Alembic creates the staging, market, analytics and signals schemas along with all tables:

```bash
uv run python -m alembic -c alembic/alembic.ini upgrade head
```

You should see output like:

```
INFO  [alembic.runtime.migration] Running upgrade  -> 001, initial schema
INFO  [alembic.runtime.migration] Running upgrade 001 -> 002, ...
```

> **Note:** The `python -m alembic` form is used because some packaging configurations produce broken console_scripts shebangs. If you see `uv run alembic` work on your system, that form is equivalent.

## 5. Generate and Load Seed Data

Generate the synthetic seed CSV files:

```bash
uv run python scripts/generate_seed_data.py
```

This creates 18 months of realistic settlement data (Aug 2024 through Feb 2026) for all 7 dairy instruments plus USDA and FRED data in `data/seed/`.

Install dbt packages and load seed reference data:

```bash
uv run dbt deps --project-dir dbt/ --profiles-dir dbt/
uv run dbt seed --project-dir dbt/ --profiles-dir dbt/
```

> **Troubleshooting:** If `uv run dbt` fails with "Failed to spawn", reinstall with `uv pip install --reinstall dbt-core dbt-postgres` to fix stale console_scripts shebangs. Alternatively, use the Python entry point:
> ```bash
> uv run python -c "
> from dbt.cli.main import dbtRunner
> dbtRunner().invoke(['deps', '--project-dir', 'dbt/', '--profiles-dir', 'dbt/'])
> "
> ```

## 6. Ingest Data

Run the ingestion script to populate all staging tables. Each source tries its live API first and falls back to seed on failure:

```bash
uv run python scripts/run_ingestion.py
```

Expected output for a live run:

```
--- CME Settlements (yfinance live) ---
  CME DC: 4,320 records (yfinance)
  CME GDK: 2,891 records (yfinance)
  ...

--- USDA Dairy (live/seed) ---
  USDA production: 312 records (live)
  ...

INGESTION SUMMARY
  cme                   live/seed hybrid  41,146 records
  usda_dairy            live              1,024 records
  ...
  TOTAL                                   50,103 records
```

CME ingestion takes 3-5 minutes due to Yahoo Finance rate limiting. The script fetches 7 instruments across 24 contract months each.

**Note on CME sources:** DC, GDK, CSC, CB, GNF and DY pull from Yahoo Finance. BLK (Block Cheese) is not available on Yahoo Finance and always uses seed data.

## 7. Run dbt Transformations

Build all staging views, market tables, analytics tables and signal models:

```bash
uv run dbt build --project-dir dbt/ --profiles-dir dbt/
```

Expected result: 211 pass, 1 warn, 0 errors. The warning is a known duplicate on NDPSR pagination boundaries that downstream models handle.

> **Troubleshooting:** If `uv run dbt` fails, see the reinstall fix in Step 5.

## 8. Build Forward Curves

Forward curves are a Dagster Python asset (not a dbt model) because dbt-postgres does not support Python models. The recommended way to build them is through the Dagster UI:

```bash
uv run python -m dagster dev -f pipelines/definitions.py
```

Open http://localhost:3000, navigate to Assets, select `forward_curves` and click Materialize.

**Alternative: build curves without Dagster** using an inline script:

```bash
uv run python -c "
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from decimal import Decimal
import pandas as pd
from src.curves.engine import MIN_KNOT_POINTS, construct_forward_curve

DB_URL = 'postgresql://dairy_intel:dairy_intel@localhost:5432/dairy_intel'
engine = create_engine(DB_URL)
Session = sessionmaker(bind=engine)
session = Session()

session.execute(text('CREATE SCHEMA IF NOT EXISTS analytics'))
session.execute(text('''
    CREATE TABLE IF NOT EXISTS analytics.forward_curves (
        commodity_symbol VARCHAR(10) NOT NULL,
        as_of_date DATE NOT NULL,
        curve_date DATE NOT NULL,
        interpolated_price DECIMAL(12,6) NOT NULL,
        days_to_delivery INTEGER NOT NULL,
        interpolation_method VARCHAR(20) NOT NULL,
        is_knot_point BOOLEAN NOT NULL,
        arbitrage_violation_flag BOOLEAN NOT NULL DEFAULT FALSE
    )
'''))
session.execute(text('TRUNCATE TABLE analytics.forward_curves'))
session.commit()

groups = session.execute(text('''
    SELECT DISTINCT commodity_symbol, settlement_date
    FROM market.mkt_daily_settlements
    WHERE is_price_valid = true
    ORDER BY commodity_symbol, settlement_date
''')).fetchall()

total_curves = 0
total_points = 0
batch_rows = []

for commodity_symbol, settlement_date in groups:
    settlements = session.execute(text('''
        SELECT contract_month, settlement_price
        FROM market.mkt_daily_settlements
        WHERE commodity_symbol = :symbol AND settlement_date = :sdate AND is_price_valid = true
        ORDER BY contract_month
    '''), {'symbol': commodity_symbol, 'sdate': settlement_date}).fetchall()

    if len(settlements) < MIN_KNOT_POINTS:
        continue

    contract_months = [row[0] for row in settlements]
    prices = [Decimal(str(row[1])) for row in settlements]

    rfr_row = session.execute(text('''
        SELECT rate_value FROM market.mkt_treasury_rates
        WHERE series_id = 'DGS3MO' AND observation_date <= :d
        ORDER BY observation_date DESC LIMIT 1
    '''), {'d': settlement_date}).fetchone()
    rfr = Decimal(str(rfr_row[0])) / Decimal('100') if rfr_row else Decimal('0.05')

    try:
        points = construct_forward_curve(
            contract_months=contract_months,
            settlement_prices=prices,
            as_of_date=settlement_date,
            risk_free_rate=rfr,
            method='cubic_spline',
        )
    except Exception:
        continue

    for point in points:
        batch_rows.append({
            'commodity_symbol': commodity_symbol,
            'as_of_date': settlement_date,
            'curve_date': point.curve_date,
            'interpolated_price': float(point.interpolated_price),
            'days_to_delivery': point.days_to_delivery,
            'interpolation_method': 'cubic_spline',
            'is_knot_point': point.is_knot_point,
            'arbitrage_violation_flag': False,
        })

    total_curves += 1
    total_points += len(points)

    if len(batch_rows) > 50000:
        df = pd.DataFrame(batch_rows)
        df.to_sql('forward_curves', engine, schema='analytics', if_exists='append', index=False, method='multi')
        batch_rows = []

if batch_rows:
    df = pd.DataFrame(batch_rows)
    df.to_sql('forward_curves', engine, schema='analytics', if_exists='append', index=False, method='multi')

session.commit()
session.close()
print(f'Built {total_curves} curves with {total_points} points')
"
```

This builds curves for all instruments across all settlement dates. Expect roughly 3,000+ curves and 1.2M+ interpolated points.

## 9. Warm Redis Cache

Load the latest forward curves into Redis for sub-millisecond API reads. Through Dagster UI, materialize the `warm_curve_cache` asset after forward curves complete.

**Alternative: warm cache without Dagster:**

```bash
uv run python -c "
import asyncio
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import redis.asyncio as aioredis
from src.cache.warming import warm_cache

DB_URL = 'postgresql://dairy_intel:dairy_intel@localhost:5432/dairy_intel'
engine = create_engine(DB_URL)
Session = sessionmaker(bind=engine)
session = Session()
redis_client = aioredis.from_url('redis://localhost:6379/0', decode_responses=True)

results = asyncio.run(warm_cache(redis_client, session))
for commodity, count in results.items():
    print(f'  {commodity}: {count} points')
print(f'Cached {len(results)} commodities, {sum(results.values())} total points')

asyncio.run(redis_client.aclose())
session.close()
"
```

## 10. Start Application Services

With data loaded, start the API and dashboard:

**Option A: Run all services in Docker** (recommended for demo):

```bash
docker compose up -d
```

This starts TimescaleDB, Redis, Dagster, FastAPI and Streamlit. Services:

| Service     | URL                          |
|-------------|------------------------------|
| Dagster UI  | http://localhost:3001         |
| API docs    | http://localhost:8001/docs    |
| Dashboard   | http://localhost:8501         |

**Option B: Run services locally** (recommended for development):

Terminal 1: API server
```bash
uv run python -m uvicorn src.api.app:create_app --factory --reload --port 8000
```

Terminal 2: Dashboard
```bash
uv run python -m streamlit run dashboard/Decision_Brief.py
```

Terminal 3: Dagster (optional)
```bash
uv run python -m dagster dev -f pipelines/definitions.py
```

Local URLs:

| Service     | URL                          |
|-------------|------------------------------|
| Dagster UI  | http://localhost:3000         |
| API docs    | http://localhost:8000/docs    |
| Dashboard   | http://localhost:8501         |

## 11. Run Tests

Run the full test suite:

```bash
uv run python -m pytest tests/ -v --cov=src --cov-report=term-missing
```

Expected: 460 passed. The suite covers unit tests with Hypothesis property-based testing, golden file regression tests, dbt data quality tests and integration tests.

Run subsets:

```bash
uv run python -m pytest tests/unit -v          # Unit tests only
uv run python -m pytest tests/integration -v    # Integration tests only
uv run python -m pytest -m live -v              # Live API tests (requires keys)
```

Run dbt tests separately:

```bash
uv run dbt test --project-dir dbt/ --profiles-dir dbt/
```

## 12. Lint and Format

Check code quality:

```bash
uv run ruff check src/ pipelines/ tests/
uv run ruff format --check src/ pipelines/ tests/
```

Auto-format:

```bash
uv run ruff format src/ pipelines/ tests/
```

## 13. Shutdown and Teardown

Stop all Docker services:

```bash
docker compose down
```

Full teardown including database volumes (destroys all data):

```bash
docker compose down -v
```

## Quick Reference: Make Targets

The Makefile provides shorthand for common operations:

| Target          | Description                                |
|-----------------|--------------------------------------------|
| `make setup`    | First-time setup (db, migrate, seed, dbt)  |
| `make up`       | Start all Docker services                  |
| `make down`     | Stop all Docker services                   |
| `make test`     | Unit tests                                 |
| `make test-all` | Full test suite with coverage              |
| `make lint`     | Lint and format check                      |
| `make format`   | Auto-format code                           |
| `make migrate`  | Run Alembic migrations                     |
| `make dbt-build`| Run dbt transformations                    |
| `make dbt-test` | Run dbt data quality tests                 |
| `make dbt-docs` | Generate and serve dbt documentation       |
| `make dagster-dev` | Launch Dagster dev server               |
| `make api-dev`  | Launch FastAPI dev server                  |
| `make dashboard-dev` | Launch Streamlit dev server           |

> **Note:** Make targets use `uv run` for all tools. Most invoke the tool directly (e.g. `uv run dbt`), while dagster, uvicorn and streamlit use the `python -m` form because their console_scripts shebangs are broken in this environment. If any other tool fails with "Failed to spawn", reinstall it with `uv pip install --reinstall <package>` to fix stale shebangs.

## Verifying the Pipeline

After completing steps 1 through 9, verify data quality with these queries:

**Check record counts:**

```bash
docker exec dairy_intel_db psql -U dairy_intel -c "
SELECT source, COUNT(*) FROM staging.raw_cme_settlements GROUP BY source;
"
```

**Verify crush margins are in the expected $2-8/cwt range:**

```bash
docker exec dairy_intel_db psql -U dairy_intel -c "
SELECT MIN(crush_margin_cwt), AVG(crush_margin_cwt), MAX(crush_margin_cwt)
FROM analytics.crush_margins;
"
```

**Check forward curve counts:**

```bash
docker exec dairy_intel_db psql -U dairy_intel -c "
SELECT COUNT(DISTINCT (commodity_symbol, as_of_date)) as curves,
       COUNT(*) as points
FROM analytics.forward_curves;
"
```

## Taking Screenshots for the README

The repository includes a script that generates chart images from seed data for use in the README and documentation:

```bash
uv run python scripts/generate_screenshots.py
```

This reads seed CSV files directly (no database required) and produces five PNG images in `docs/images/`:

| Image                       | Content                                         |
|-----------------------------|------------------------------------------------ |
| `forward-curves.png`        | DC forward curve with knot points               |
| `historical-comparison.png` | Term structure evolution (current, 30d, 90d)     |
| `crush-margins.png`         | Dairy crush margin time series with average line |
| `trade-signals.png`         | Signal distribution by commodity and direction   |
| `seasonality.png`           | Current year vs historical seasonal pattern      |

The script uses Plotly with the `kaleido` rendering engine. If `kaleido` is not installed, run `uv sync --all-extras` first.

To update screenshots after changing seed data or chart styling:

1. Regenerate seed data if needed: `uv run python scripts/generate_seed_data.py`
2. Run the screenshot script: `uv run python scripts/generate_screenshots.py`
3. Review the output in `docs/images/`
4. Commit the updated PNGs
