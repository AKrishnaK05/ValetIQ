# Redis failure policy

**Status** Accepted for the operational deployment.

Operational deployments use a shared authenticated Redis server. The Redis connection pool reconnects on later commands after a transient failure. Automatic command retries are disabled because a lost response might follow a successful write. The in-memory substitute is an explicit development choice or a test override and is refused in production.

Liveness remains independent of PostgreSQL and Redis. Readiness probes both required dependencies and returns 503 with dependency booleans on failure. Dependency state changes are logged without connection details. Rate-limited operations return 503 with `RATE_LIMIT_UNAVAILABLE` when Redis protection cannot be applied. The rate limiter installs or repairs the counter expiry atomically in Redis and retains the original fixed-window limits.

Operations whose authoritative state is PostgreSQL can continue during a Redis-only outage. Live publishing is best effort and logs failures without channel names or payloads. Redis-dependent WebSockets close with 1013 on failure. A new connection can subscribe after Redis recovers. Clients should use the authoritative REST state after a missed update. Redis Pub/Sub does not replay missed messages. Worker coordination, durable event delivery, and broader client reconnection behavior are follow-up work.
