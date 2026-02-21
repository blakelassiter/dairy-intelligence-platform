## ADR-014: Schema Migrations - Alembic

**Context:** The staging schema and reference tables need versioned, reversible migrations. dbt manages its own tables in market and analytics schemas, but staging tables and reference data (commodity_specs, data source configuration) need explicit migration management.

**Options Considered:**
- Alembic (SQLAlchemy's migration tool, Python-native, auto-generates from models)
- Flyway (Java-based, plain SQL migration files, widely used in JVM shops)
- Raw SQL scripts with manual version tracking
- Django migrations (requires Django ORM, heavy dependency for non-Django project)

**Decision:** Alembic

**Rationale:** Alembic is the natural complement to SQLAlchemy, which we already use for staging table definitions and Dagster's database interactions. It auto-generates migration scripts by diffing SQLAlchemy model definitions against the current database state - you change the model, run `alembic revision --autogenerate` and it produces the ALTER TABLE statements. Both upgrade and downgrade paths are generated, enabling safe rollbacks.

Flyway is solid but Java-based. In a Python project, adding a JVM dependency for migrations is unnecessary friction. Flyway also requires hand-written SQL for every migration rather than auto-generating from model definitions. Raw SQL scripts work at small scale but lose version tracking, dependency ordering and rollback capability as the schema grows.

**Ownership boundary with dbt:** Alembic owns the staging schema and any reference/config tables. dbt owns market and analytics schemas through its own materialization. This is a clean split - Alembic manages tables that Dagster writes to, dbt manages tables that dbt creates. No conflicts.

**Consequences:**
- alembic/ directory at project root with env.py and versions/
- SQLAlchemy models in src/models/ define staging tables and reference tables
- `alembic revision --autogenerate` for new migrations
- `alembic upgrade head` runs as part of Docker Compose startup (init-db.sh)
- Seed data for reference tables (commodity_specs) loaded via a data migration
- Downgrade support for safe rollback of failed migrations
- CI validates that migrations are in sync with models (`alembic check`)

**Revisit Trigger:** None - Alembic is standard for SQLAlchemy projects.

---
