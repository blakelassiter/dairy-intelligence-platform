## ADR-005: Caching - Redis

**Context:** The sub-100ms query latency target for curve data requires a caching layer between the API and the database. Forward curves are computed on a schedule (daily after settlement data arrives) and served many times before the next update.

**Options Considered:**
- Redis (dedicated cache, sorted sets, TTL management, pub/sub)
- Application-level cache (in-memory dict, functools.lru_cache)
- Memcached (simple key-value, no data structures)
- No cache (optimize PostgreSQL queries directly)

**Decision:** Redis

**Rationale:** Redis sorted sets are a natural data structure for forward curves. A forward curve is an ordered set of (delivery_date, price) pairs - exactly what a sorted set stores. The score is the delivery date (as epoch), the member is the serialized price point. Range queries by date are O(log(N) + M) which easily hits sub-millisecond for 24 contract months.

Beyond sorted sets, Redis provides TTL-based expiration (curves automatically invalidate when new settlements arrive), pub/sub for cache invalidation signals and atomic operations for updating entire curves without serving partial data.

Application-level caching (lru_cache) works for single-process deployments but doesn't share state across API worker processes. Memcached lacks sorted sets and TTL granularity. Skipping the cache entirely means every API request hits TimescaleDB - fine at POC traffic levels but doesn't demonstrate production architecture.

**Consequences:**
- Redis runs as a Docker Compose service
- Forward curves stored as sorted sets: key = `curve:{commodity}:{as_of_date}`
- Latest curve pointer: `curve:{commodity}:latest` -> as_of_date
- TTL set to match data source update frequency (24h for daily settlements)
- Cache warming on pipeline completion (Dagster sensor triggers cache update)
- API reads from Redis first, falls back to TimescaleDB on cache miss
- Sub-100ms latency validated with response timing middleware

**Revisit Trigger:** If cache hit rates drop below 90% or memory usage becomes problematic, evaluate whether continuous aggregates in TimescaleDB can serve the latency target without Redis.

---
