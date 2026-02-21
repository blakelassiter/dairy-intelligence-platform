# Dairy Intelligence Platform - Data Source Inventory

## Pre-Build Decisions

Before diving into sources, a few toolchain decisions to lock down:

**Confirmed:**
- **uv** for Python package management (not pip, not poetry)
- **GitHub** as repo host (your account)
- **Docker Compose** for local dev orchestration

**Additional decisions needed:**
- **Python version:** 3.12 is the sweet spot - broad library support, performance improvements, uv handles it natively
- **Pre-commit hooks:** ruff for linting/formatting (replaces black + isort + flake8), mypy for type checking
- **CI:** GitHub Actions (free for public repos, integrates natively)
- **Testing:** pytest with pytest-asyncio for FastAPI tests, pytest-cov for coverage
- **Secrets management:** .env files locally (never committed), GitHub Secrets for CI. API keys for USDA NASS and FRED are required before any data flows
- **License:** MIT (standard for portfolio projects, no restrictions on Vadar Alpha reviewing the code)

Let me know if any of those need adjustment.

---

## Data Source Inventory

### Source 1: USDA NASS Quick Stats API

**Priority: PRIMARY - backbone of the dairy reference implementation**

| Attribute | Detail |
|-----------|--------|
| URL | `https://quickstats.nass.usda.gov/api/api_GET/` |
| Auth | Free API key (register at quickstats.nass.usda.gov/api) |
| Format | JSON or CSV |
| Rate Limits | 50,000 records per query. No documented daily call limit but be respectful |
| Update Frequency | Varies by report: weekly (NDPSR), monthly (Dairy Products, Milk Production), annual (Census) |
| Historical Depth | Back to 1997 (Census), many surveys go to 1980s+ |
| License | Creative Commons CC-Zero (public domain) |
| Cost | Free |

**What we get:**
- Milk production by state (monthly) - commodity_desc=MILK, statisticcat_desc=PRODUCTION
- Milk prices received by farmers (monthly) - commodity_desc=MILK, statisticcat_desc=PRICE RECEIVED
- Dairy product production: cheese, butter, whey, NFDM (monthly)
- Dairy product prices (monthly averages)
- Cold storage inventories (monthly)

**Data quality challenges (from interview guide Section 3.2):**
- Values are strings with commas: "2,640,000,000" needs parsing
- Special values require explicit handling: (D) = withheld, (Z) = less than half rounding unit, (NA) = not available, (S) = suppressed
- 50K record pagination required for historical backfills
- Schema is stable but USDA periodically adds new commodity_desc values

**Pipeline implications:**
- Dagster assets per report type with schedules aligned to USDA release calendar
- Staging layer stores raw JSONB, transformation layer handles type coercion and special values
- Pagination logic for historical pulls exceeding 50K records
- Schema detection for unexpected new values (log and continue, don't fail)

**Dairy-relevant query parameters:**
```
commodity_desc: MILK, CHEESE, BUTTER, WHEY, NONFAT DRY MILK
group_desc: DAIRY
statisticcat_desc: PRODUCTION, PRICE RECEIVED, INVENTORY, SALES
agg_level_desc: NATIONAL, STATE
freq_desc: MONTHLY, WEEKLY, ANNUAL
```

---

### Source 2: CME Group Daily Settlement Data

**Priority: PRIMARY - futures prices are the core input for forward curve construction**

| Attribute | Detail |
|-----------|--------|
| URL (Daily Bulletin) | `https://www.cmegroup.com/daily_bulletin/current/Section03_Agricultural_Futures.pdf` |
| URL (Product Pages) | `https://www.cmegroup.com/markets/agriculture/dairy/class-iii-milk.html` |
| URL (DataMine) | `https://datamine.cmegroup.com/` (free tier, delayed to midnight CT) |
| Auth | Free CME login for DataMine; no auth for Daily Bulletin PDFs |
| Format | PDF (Daily Bulletin), HTML (product pages), CSV (DataMine) |
| Rate Limits | Undocumented for web; DataMine has account-based limits |
| Update Frequency | Daily (business days). Bulletin at ~midnight CT next day. DataMine free tier also midnight CT |
| Historical Depth | DataMine: years of history. Bulletin: current day only |
| License | CME terms of service - free for personal/non-commercial use, delayed data |
| Cost | Free (delayed). Real-time or pre-midnight requires paid subscription |

**What we get - dairy futures contracts:**

| Product | Symbol | Contract Size | CME Product Code |
|---------|--------|---------------|------------------|
| Class III Milk | DC | 200,000 lbs | DC |
| Class IV Milk | GDK | 200,000 lbs | GDK |
| Cash-Settled Cheese | CSC | 20,000 lbs | CSC |
| Block Cheese | BLK | 20,000 lbs | BLK (newer) |
| Cash-Settled Butter | CB | 20,000 lbs | CB |
| Nonfat Dry Milk | GNF | 44,000 lbs | GNF |
| Dry Whey | DY | 44,000 lbs | DY |

All dairy contracts list 24 consecutive months. All are cash-settled against USDA prices.

**Data acquisition strategy (three approaches, ordered by reliability):**

1. **CME DataMine (Standard Settlement files)** - Free with CME login. CSV format, midnight CT publication. This is the cleanest path. Requires manual download or scripting their download portal. May require accepting additional terms.

2. **CME Daily Bulletin PDFs** - Publicly available, no login. Requires PDF parsing (the bulletin is a fixed-format PDF with settlement prices, volume, open interest). Parsing is brittle but the format rarely changes. Section 03 covers Agricultural Futures including dairy.

3. **CME Product Pages (HTML scraping)** - Each product has a quotes page showing settlements by contract month. HTML structure changes occasionally. Least reliable long-term but works for a POC.

**Recommended approach for POC:** Start with a **seed data file** (CSV) containing 6-12 months of historical daily settlements manually collected, then build the daily pipeline against DataMine or product page scraping. This derisks the build - we can demonstrate the full architecture without being blocked by CME access issues.

**Pipeline implications:**
- Daily Dagster schedule triggered after midnight CT
- Parse settlement price, volume, open interest, high, low, open for each contract month
- Store raw and normalized: raw preserves source format, normalized converts to standard decimals
- Contract month mapping: futures expire monthly, need to track front month vs. deferred months
- Settlement price for expired contracts comes from USDA (final settlement)

---

### Source 3: FRED (Federal Reserve Economic Data) API

**Priority: SECONDARY - economic context, risk-free rates for curve analytics**

| Attribute | Detail |
|-----------|--------|
| URL | `https://api.stlouisfed.org/fred/` |
| Auth | Free API key (register at fred.stlouisfed.org) |
| Format | JSON or XML |
| Rate Limits | 120 requests per 60 seconds |
| Update Frequency | Varies by series - daily for rates, monthly for most economic indicators |
| Historical Depth | Decades (many series back to 1950s+) |
| License | Free for non-commercial and commercial use with attribution |
| Cost | Free |

**Relevant series:**

| Series ID | Description | Frequency | Use Case |
|-----------|-------------|-----------|----------|
| DGS1MO through DGS30 | Treasury constant maturity rates | Daily | Risk-free rates for arbitrage-free curve constraints |
| WPU023 | PPI: Dairy Products | Monthly | Inflation context, macro overlay |
| DCOILWTICO | WTI Crude Oil | Daily | Energy cost correlation (demonstrates commodity-agnostic) |
| GASREGW | Regular gasoline price | Weekly | Logistics cost correlation |
| CPIUFDNS | CPI: Food | Monthly | Consumer price context |
| FEDFUNDS | Federal Funds Rate | Daily | Monetary policy context |

**Why this matters for the POC:**
- Treasury rates feed the cost-of-carry model: F(t) <= S * e^((r+u-y)*t) where r = risk-free rate
- PPI Dairy provides macro validation of forward curve signals
- Energy prices demonstrate the commodity-agnostic architecture (same pipeline, different asset class)
- Python library: `fredapi` (maintained, ~1M monthly downloads) or direct REST calls

---

### Source 4: CME Spot Call Data

**Priority: SECONDARY - physical market price discovery for basis calculations**

| Attribute | Detail |
|-----------|--------|
| URL | `https://www.cmegroup.com/trading/agricultural/spot-call-data.html` |
| Auth | None (public web page) |
| Format | HTML (structured tables) |
| Update Frequency | Daily (business days) - spot calls happen weekday mornings |
| Historical Depth | Current day only on the web page |
| License | CME terms |
| Cost | Free |

**What we get:**
- Daily CME spot call prices for: 40-lb Block Cheddar, 500-lb Barrel Cheddar, Butter, Nonfat Dry Milk, Dry Whey
- These are the physical market prices that feed USDA's NDPSR calculations
- Basis = Spot Price - Nearest Futures Price

**Why this matters:** Spot call data is the bridge between physical and financial markets. The basis calculation (spot vs. futures) is a key feature from the whitepaper's basis risk management section. Even if we scrape just the current day, having spot prices alongside futures creates a richer dataset.

**Pipeline implications:**
- HTML scraping with BeautifulSoup, daily schedule
- Small dataset (5 products, one price each)
- Store as time series for historical basis analysis
- Fragile source - HTML structure may change, build with fallback/alerting

---

### Source 5: Nasdaq Data Link (formerly Quandl)

**Priority: EXPLORATORY - potential free futures data, needs validation**

| Attribute | Detail |
|-----------|--------|
| URL | `https://data.nasdaq.com/` |
| Auth | Free API key |
| Format | JSON, CSV |
| Rate Limits | Free tier: 300 API calls per 10 seconds, 50 calls per day for anonymous |
| Historical Depth | Varies by dataset - some have decades |
| License | Varies by dataset |
| Cost | Free tier available, premium datasets require subscription |

**Potentially useful free datasets:**
- Wiki Continuous Futures (community-curated, may include dairy)
- FRED mirror (but we already have direct FRED access)
- CME settlement data mirrors (need to verify current availability)

**Caution:** Nasdaq Data Link's free offering has shrunk significantly since the Quandl acquisition. Many previously free datasets are now premium. Need to validate which dairy-relevant data is still freely available before depending on this source.

**Recommendation:** Register for API key and test during Phase 1. If dairy futures settlements are available free, this becomes a cleaner alternative to CME scraping. If not, deprioritize.

---

### Source 6: EIA (Energy Information Administration) API

**Priority: SECONDARY - demonstrates commodity-agnostic architecture with energy data**

| Attribute | Detail |
|-----------|--------|
| URL | `https://api.eia.gov/v2/` |
| Auth | Free API key (register at eia.gov) |
| Format | JSON |
| Rate Limits | Undocumented but generous for normal use |
| Update Frequency | Varies: weekly for petroleum, monthly for natural gas, hourly for electricity |
| Historical Depth | Decades |
| License | Public domain (US government) |
| Cost | Free |

**Relevant series for commodity-agnostic demo:**

| Series | Description | Use Case |
|--------|-------------|----------|
| PET.RWTC.D | WTI Crude Oil spot | Energy forward curve demo |
| NG.RNGWHHD.D | Henry Hub natural gas spot | Second commodity class |
| ELEC.PRICE | Wholesale electricity prices | Maps to your HData FERC/EIA experience |

**Why include this:** The HData parallel is a major talking point. Showing that the same architecture ingests EIA energy data alongside USDA dairy data proves the commodity-agnostic claim. The pipeline patterns (government API, release schedules, data quality checks) are identical to what you built at HData for FERC/EIA data. Orion Yeung and Stephen Pounds would both recognize this as evidence of transferable domain expertise.

---

### Source 7: CFTC Commitments of Traders (COT) Reports

**Priority: LOW - enrichment data, nice-to-have for market sentiment**

| Attribute | Detail |
|-----------|--------|
| URL | `https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm` |
| Auth | None |
| Format | CSV (bulk download) or API via third-party wrappers |
| Update Frequency | Weekly (released Fridays, data as of Tuesday) |
| Historical Depth | Back to 1986 |
| License | Public domain (US government) |
| Cost | Free |

**What we get:** Positioning data for dairy futures - how many contracts are held long vs. short by commercials (hedgers) vs. non-commercials (speculators). Useful for market sentiment analysis on the dashboard but not required for forward curve construction.

---

### Source 8: Seed/Synthetic Data (Bootstrap Source)

**Priority: CRITICAL for build velocity**

For initial development and testing, we need seed data that doesn't depend on live API access. This serves three purposes: (1) unblocks development before API keys are provisioned, (2) provides deterministic test data for CI, (3) gives us a realistic demo dataset for README screenshots.

**Approach:**
- Generate synthetic CME settlement data using realistic price ranges and seasonality patterns
- Class III Milk: $16-22/cwt range, spring flush depression, fall recovery
- Butter: $2.00-3.50/lb, seasonal patterns
- Cheese: $1.40-2.20/lb, correlated with Class III
- Include 24 contract months with proper term structure (contango/backwardation)
- Store as CSV fixtures in `tests/fixtures/` and `data/seed/`
- Dagster pipeline should work identically against seed data and live APIs

This is not fabricated data presented as real - it's clearly labeled synthetic data for development and testing, with a one-command switch to live sources.

---

## Source Availability Summary

| Source | Auth Required | Registration Time | First Data Available | Reliability |
|--------|--------------|-------------------|---------------------|-------------|
| USDA NASS | API key | Minutes (email) | Immediate after key | High - government API, stable |
| CME DataMine | CME login | Minutes | Same day (midnight CT) | Medium - terms may restrict scraping |
| CME Daily Bulletin | None | None | Immediate | Medium - PDF parsing is brittle |
| FRED | API key | Minutes (email) | Immediate after key | High - government API, stable |
| CME Spot Call | None | None | Immediate | Low - HTML scraping, structure changes |
| Nasdaq Data Link | API key | Minutes | Immediate for free data | Medium - free tier shrinking |
| EIA | API key | Minutes (email) | Immediate after key | High - government API, stable |
| CFTC COT | None | None | Immediate (CSV download) | High - stable format |
| Seed Data | None | None | Generated at build time | N/A - synthetic |

---

## Recommended Registration Checklist

Before starting Phase 1, register for these API keys:

1. [ ] **USDA NASS** - https://quickstats.nass.usda.gov/api (required)
2. [ ] **FRED** - https://fred.stlouisfed.org/docs/api/api_key.html (required)
3. [ ] **CME Group** - https://login.cmegroup.com/ (required for DataMine)
4. [ ] **EIA** - https://www.eia.gov/opendata/register.php (optional, Phase 2+)
5. [ ] **Nasdaq Data Link** - https://data.nasdaq.com/sign-up (optional, exploratory)

All registrations are free and typically provision keys within minutes via email.

---

## Data Model Implications

The source inventory drives several architectural decisions:

**1. Ingestion cadence is mixed:** USDA is weekly/monthly batch, CME is daily batch (delayed), FRED is daily, spot call is daily. No real-time streaming in the POC - this is intentional. Streaming (WebSocket) would be a separate POC (Section 12.6 from the interview guide). Daily batch with Redis caching delivers sub-100ms reads without streaming complexity.

**2. Government APIs are the most reliable sources.** USDA NASS, FRED and EIA are all stable, well-documented, free, CC-Zero or public domain. Build the primary pipeline around these. CME data is more complex to acquire but essential for futures prices.

**3. The periodic table maps directly to data sources.** From the whitepaper:
- Periods 1-3 (raw inputs, USDA classes, physical products) = USDA NASS
- Period 4 (CME spot prices) = CME Spot Call scraping
- Periods 5-6 (futures, options) = CME settlements via DataMine or Bulletin
- Periods 7-8 (risk management, analytics) = calculated from the above

**4. Forward curve construction needs:** For each commodity (Class III, IV, Butter, Cheese, NFDM, Dry Whey):
- Settlement prices for all 24 active contract months (from CME)
- Historical settlements for comparison curves (today vs. 30/90 days ago)
- Spot prices for basis calculation (from CME Spot Call or USDA NDPSR)
- Risk-free rates for arbitrage-free constraints (from FRED Treasury yields)

**5. Crush margin calculation needs simultaneous data:** Crush Margin = (P_cheese x Y_cheese + P_whey x Y_whey) - P_milk. This requires Class III futures + Cheese futures + Dry Whey futures to be fresh and aligned by date. The pipeline must ensure atomic updates across related instruments.

---

## Next Steps

With the data source inventory established, the next deliverable should be the **Architecture Decisions Document (ADR)** covering:

1. Why uv over pip/poetry
2. Why PostgreSQL/TimescaleDB over dedicated TSDB
3. Why Dagster over Airflow/Prefect
4. Why FastAPI for the API layer
5. Why Redis for caching (sorted sets for curve data)
6. Why cubic spline with arbitrage-free constraints
7. How seed data bootstraps development
8. Schema design: staging -> market -> analytics separation
9. Testing strategy for financial calculations
10. Docker Compose service topology

Then the repo structure, then the phased build plan.
