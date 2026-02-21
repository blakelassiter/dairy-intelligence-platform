## ADR-015: Logging - structlog with JSON Output

**Context:** The pipeline, API and orchestrator all need structured logging that supports current debugging needs and future observability infrastructure.

**Options Considered:**
- Python built-in `logging` module (standard library, unstructured text by default)
- structlog (structured JSON output, context binding, processor pipeline)
- loguru (developer-friendly, colorized output, simple API)

**Decision:** structlog

**Rationale:** The deciding factor is forward compatibility with observability platforms. structlog outputs JSON by default. Every log line is a machine-parseable JSON object with timestamp, level, event name and arbitrary context fields. This format is directly ingestable - with zero reformatting - by every serious observability tool: Grafana Loki, Datadog, AWS CloudWatch Logs Insights, ELK stack, Splunk.

If this POC becomes a Vadar Alpha production system (or if you want to demo observability in the interview), adding Grafana + Loki is a configuration change, not a logging rewrite. The logs are already in the right format.

structlog's context binding is particularly valuable for pipeline work. You bind commodity, pipeline stage and run ID once at the top of a pipeline execution, and every subsequent log line in that context automatically includes those fields:

```python
log = structlog.get_logger().bind(commodity="DC", run_id="2026-02-16-001")
log.info("settlements_fetched", count=24)
log.info("curve_constructed", points=365, method="cubic_spline")
# Both lines include commodity and run_id automatically
```

Python's built-in logging can output JSON with additional configuration (python-json-logger or custom formatters), but it requires more setup and the context binding pattern is manual. loguru has great developer UX with colorized terminal output but its format is optimized for human readability, not machine parsing. It can output JSON via a custom sink but that's working against the grain of the tool.

structlog handles both use cases natively: JSON for production/CI, colorized human-readable output for local development, switched by a single configuration flag.

**Consequences:**
- structlog in dependencies
- Shared logging configuration in src/core/logging.py
- JSON output in Docker/CI environments, colorized console output in local dev
- Context binding at pipeline entry points (commodity, run_id, source)
- Request ID binding in FastAPI middleware for API call tracing
- Log levels: DEBUG for data details, INFO for pipeline events, WARNING for data quality issues, ERROR for failures
- Compatible with future Grafana Loki, Datadog or CloudWatch integration without changes

**Revisit Trigger:** None. If observability tooling is added later, structlog logs work immediately.

---
