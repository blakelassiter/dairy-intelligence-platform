## ADR-004: API Framework - FastAPI

**Context:** The platform needs a REST API to serve forward curve data, settlement histories, crush margins and analytical results. Consumers include the Streamlit dashboard, potential external clients and Jupyter notebooks for analysis.

**Options Considered:**
- FastAPI (Python, async-native, auto-generated OpenAPI docs)
- Flask (Python, synchronous, mature ecosystem)
- Django REST Framework (Python, batteries-included, heavy)
- Spring Boot (Java/Kotlin - what Cameron Smart uses at Vadar Alpha)

**Decision:** FastAPI

**Rationale:** FastAPI is the natural choice for a Python data platform. It's async-native (important for serving data while pipeline tasks run), generates OpenAPI/Swagger docs automatically (interview demo value) and integrates directly with Pydantic for request/response validation. Type hints in FastAPI route handlers become the API contract - no separate schema definition needed.

The Pydantic integration is particularly important for financial data. Settlement prices, curve points and margin calculations all have precise type and range constraints. Pydantic's strict mode catches type coercion bugs at the API boundary rather than letting invalid data propagate to downstream calculations.

Flask would work but requires more manual setup for async, docs and validation. Django is too heavy for a focused API. Spring Boot is what Vadar Alpha's platform engineer uses but the POC is a Python project demonstrating data architecture skills, not a Java application.

**Consequences:**
- Async route handlers for non-blocking data serving
- Pydantic models for all request/response schemas (strict mode)
- Auto-generated OpenAPI docs at /docs (Swagger UI) and /redoc
- Dependency injection for database sessions and Redis connections
- Response caching middleware backed by Redis
- Health check and readiness endpoints for Docker Compose orchestration

**Revisit Trigger:** If the API layer needs to integrate directly with Spring Boot services, evaluate a shared API gateway pattern rather than rewriting in Java.

---
