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
