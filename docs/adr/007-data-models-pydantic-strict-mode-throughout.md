## ADR-007: Data Models - Pydantic Strict Mode Throughout

**Context:** Financial data pipelines have zero tolerance for silent type coercion. A settlement price stored as a string instead of a Decimal, or a date parsed as a datetime, can produce incorrect forward curves and margin calculations.

**Options Considered:**
- Pydantic v2 strict mode (validates types at boundaries, fast Rust core)
- dataclasses + manual validation (standard library, no dependencies)
- attrs (lightweight, fast, flexible)
- No formal models (dicts throughout)

**Decision:** Pydantic v2 with strict mode for all external data boundaries

**Rationale:** Pydantic is already a FastAPI dependency so it adds no new weight. Strict mode rejects implicit type coercion: if a field is typed as `Decimal`, passing a float raises a validation error rather than silently converting. For financial data this is the right default. The USDA API returns prices as comma-formatted strings ("2,640,000,000") - Pydantic validators handle the parsing explicitly rather than relying on implicit behavior.

Beyond type safety, Pydantic models serve as living documentation of data contracts. A `SettlementPrice` model that requires `commodity: CommodityEnum`, `contract_month: date`, `price: Decimal`, `volume: int` is both a validation layer and a schema definition that anyone reviewing the code can read.

Pydantic v2's Rust-based core is ~5-20x faster than v1, eliminating the historical performance concern.

**Consequences:**
- Pydantic BaseModel subclasses for all external data: API responses, USDA records, CME settlements
- Strict mode enabled: `model_config = ConfigDict(strict=True)`
- Decimal type for all prices and financial quantities (never float)
- Custom validators for USDA special values ((D), (Z), (NA), (S))
- Settings management via pydantic-settings (reads .env files, validates config)
- SQLAlchemy models separate from Pydantic models, with explicit mapping functions
- Serialization to/from Redis using Pydantic's .model_dump_json() / .model_validate_json()

**Revisit Trigger:** None - Pydantic strict mode is pure upside for this use case.

---
