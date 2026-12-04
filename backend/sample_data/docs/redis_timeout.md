# Redis Timeout & Cache Unavailability Runbook

**Category:** runbook
**Service:** session-service
**Error Codes:** ERR_REDIS_TIMEOUT, ERR_CACHE_UNAVAILABLE
**Tags:** redis, cache, latency, socket-timeout, failover

## Overview
`session-service` relies on a clustered Redis deployment for user session validation, feature flag caching, and short-lived idempotency keys. When Redis command latency spikes or TCP connections stall, `session-service` raises `ERR_REDIS_TIMEOUT` (`redis.exceptions.TimeoutError`) or `ERR_CACHE_UNAVAILABLE`, causing authentication middleware and API gateways to fail open or return 503 Service Unavailable. This runbook outlines rapid triage for Redis network stalls, single-threaded command blocking, and primary-replica failover delays.

## Symptoms & Log Signatures
During a Redis timeout incident, `session-service` emits bursts of `WARN` and `ERROR` JSON logs with `error_code: "ERR_REDIS_TIMEOUT"` and messages such as `Timeout reading from socket (timeout=2.0s)` or `Error while reading from redis-primary.internal:6379`. Stack traces typically point to `redis.connection.SocketBuffer._read_from_socket` or `SessionStore.get_session`. Simultaneously, CPU usage on the Redis primary may look deceptively low if the stall is caused by network packet loss, or pinned at 100% on a single core if an expensive `O(N)` command is blocking the event loop.

## Root Causes
1. **Blocking `O(N)` Commands on Production Primary:** Administrative scripts or unpaginated code executing `KEYS *`, `SMEMBERS` on huge sets, or large `HGETALL` payloads stall Redis's single-threaded command processor for hundreds of milliseconds.
2. **Large Value Serialization & Network Saturation:** Storing multi-megabyte JSON session blobs in Redis saturates NIC bandwidth and triggers client read timeouts across concurrent requests.
3. **BGSAVE / AOF Rewrite Fork Latency:** Memory-heavy fork operations on host VMs without transparent huge pages (THP) disabled cause multi-second pause spikes.
4. **Stale DNS or Unhandled Cluster Failover:** After an automated Redis Sentinel or Cluster promotion, clients holding persistent connections to the demoted node wait until OS TCP retransmission timeouts expire instead of reconnecting cleanly.

## Diagnostic Commands
Check Redis latency spikes and slow commands directly via `redis-cli`:

```bash
redis-cli -h redis-primary.internal -p 6379 --latency-history -i 1
redis-cli -h redis-primary.internal -p 6379 SLOWLOG GET 20
redis-cli -h redis-primary.internal -p 6379 INFO clients
redis-cli -h redis-primary.internal -p 6379 INFO memory
```

Look for `instantaneous_ops_per_sec` drops, `used_memory_rss` approaching host RAM limits, `rejected_connections > 0`, and slowlog entries exceeding `50000` microseconds (50ms). Also verify client-side socket metrics (`tcp_retrans_segs`) on `session-service` nodes.

## Step-by-Step Remediation
1. **Kill Blocking Commands:** If `SLOWLOG GET` or `CLIENT LIST` reveals an active `KEYS *` or runaway Lua script, terminate it immediately with `SCRIPT KILL` or `CLIENT KILL ID <id>`.
2. **Refresh Client Connection Pools:** Trigger a graceful rolling restart of `session-service` pods if clients are pinned to a stale IP after a Sentinel/Elasticache failover, or ensure `retry_on_timeout=True` and `socket_connect_timeout=1.0` are configured.
3. **Enable Read-Replica Fallback or Circuit Breaker:** Activate the `SESSION_CACHE_BYPASS_ON_TIMEOUT=true` feature flag (if safe for non-critical metadata) or route read-only lookups to healthy Redis replicas while primary recovers.
4. **Disable Transparent Huge Pages & Cap Key Sizes:** Confirm `/sys/kernel/mm/transparent_hugepage/enabled` is set to `never` on self-managed Redis nodes and expire oversized keys (`OBJECT ENCODING` / `MEMORY USAGE <key>`).
5. **Tune Client Pool Timeouts:** Standardize `socket_timeout=2.0`, `socket_connect_timeout=1.0`, `health_check_interval=30`, and `max_connections=100` per worker process.

## Prevention
Block dangerous commands (`KEYS`, `FLUSHALL`, `FLUSHDB`) in `redis.conf` via `rename-command`, enforce key-size telemetry on `session-service` serialization paths, and configure alerting on `redis_slowlog_length` growth and `redis_connected_clients > 0.8 * maxclients`.
