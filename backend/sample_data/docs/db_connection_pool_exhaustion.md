# Database Connection Pool Exhaustion Runbook

**Category:** runbook
**Service:** billing-service
**Error Codes:** ERR_DB_POOL_EXHAUSTED, SQLSTATE_53300
**Tags:** postgresql, sqlalchemy, connection-pool, timeouts, database

## Overview
Database connection pool exhaustion occurs when `billing-service` workers request database connections faster than active connections are returned to the SQLAlchemy `QueuePool` or PgBouncer pool, or when PostgreSQL hits `max_connections`. Once all checked-out connections and overflow slots are occupied for longer than `pool_timeout`, incoming API requests block and eventually fail with `TimeoutError` or `FATAL: remaining connection slots are reserved`. This runbook documents how to confirm pool saturation, isolate the root cause, and restore healthy throughput without dropping committed billing transactions.

## Symptoms & Log Signatures
Engineers typically observe a sharp spike in p99 API latency followed by cascading 500 responses across checkout and invoice endpoints. Standard JSON application logs emit `ERROR` and `FATAL` events on `billing-service` containing `ERR_DB_POOL_EXHAUSTED` or `SQLSTATE_53300`. Typical log messages include `QueuePool limit of size 20 overflow 10 reached, connection timed out, timeout 30.00` and `OperationalError: (psycopg.OperationalError) connection timeout expired`. Downstream health checks may simultaneously report readiness probe failures when `/readyz` attempts a lightweight `SELECT 1` against the exhausted pool.

## Root Causes
1. **Slow or Unindexed Queries Holding Connections:** A newly deployed query performing a sequential scan on a multi-million-row `invoices` or `ledger_entries` table holds connections open for several seconds, reducing pool turnover.
2. **Long-Lived Transactions Waiting on External I/O:** Calling third-party payment gateways or webhook endpoints inside an open SQLAlchemy `Session` context prevents the connection from returning to the pool until HTTP timeouts expire.
3. **Leaked Sessions in Background Tasks:** Async tasks or exception branches that open `SessionLocal()` manually without a `try/finally: db.close()` block permanently leak connections until worker restart.
4. **Undersized Pool or Unbounded Pod Autoscaling:** Horizontal Pod Autoscaler scaling `billing-service` from 8 to 40 replicas can exceed PostgreSQL's `max_connections` if each pod maintains `pool_size=20` and `max_overflow=10` without PgBouncer transaction pooling.

## Diagnostic Commands
Connect to PostgreSQL as an administrative user and inspect active and idle-in-transaction connections grouped by application name and state:

```sql
SELECT state, wait_event_type, wait_event, count(*) AS total
FROM pg_stat_activity
WHERE datname = 'support_platform'
GROUP BY state, wait_event_type, wait_event
ORDER BY total DESC;
```

Identify long-running queries or connections stuck in `idle in transaction` for more than 30 seconds:

```sql
SELECT pid, usename, application_name, state, now() - xact_start AS xact_age, left(query, 120) AS query_snippet
FROM pg_stat_activity
WHERE state <> 'idle'
  AND now() - xact_start > interval '30 seconds'
ORDER BY xact_age DESC;
```

Verify SQLAlchemy pool metrics and PgBouncer `SHOW POOLS;` output to confirm whether `cl_waiting` is greater than zero and `sv_active` equals `max_client_conn` or `pool_size`.

## Step-by-Step Remediation
1. **Mitigate Immediate Outage:** If connections are wedged in `idle in transaction` due to an upstream network stall or bug, terminate only the stale client backends older than 5 minutes using `SELECT pg_terminate_backend(pid)` after confirming they are not critical migration jobs.
2. **Enable or Tune PgBouncer Transaction Pooling:** Route `billing-service` through PgBouncer in `transaction` pool mode (`default_pool_size = 40`, `max_client_conn = 1000`) and set `pool_pre_ping=True` and `pool_recycle=1800` in SQLAlchemy.
3. **Move External HTTP Calls Outside Transactions:** Refactor checkout handlers so Stripe/payment HTTP requests execute before opening the database write transaction or after committing an initial `pending` record.
4. **Enforce Statement and Idle Transaction Timeouts:** Configure PostgreSQL role defaults `ALTER ROLE billing_app SET statement_timeout = '10s';` and `SET idle_in_transaction_session_timeout = '15s';` so runaway queries cannot hold pool slots indefinitely.
5. **Roll Back Offending Query Deployments:** If `pg_stat_activity` points to a newly introduced query without an index, add the missing concurrent index (`CREATE INDEX CONCURRENTLY`) or roll back the release.

## Prevention
Add Prometheus alerts when `sqlalchemy_pool_checkedout / sqlalchemy_pool_size > 0.80` for 3 consecutive minutes or when `pg_stat_activity` exceeds 75% of `max_connections`. Enforce a CI static check requiring context-managed `with SessionLocal() as db:` usage and include load testing with realistic external API latency spikes before promoting database-heavy releases.
