# PostgreSQL Deadlock (`SQLSTATE 40P01`) Troubleshooting Guide

**Category:** runbook
**Service:** inventory-service
**Error Codes:** ERR_PG_DEADLOCK, SQLSTATE_40P01
**Tags:** postgresql, deadlock, transactions, locking, concurrency

## Overview
A PostgreSQL deadlock (`SQLSTATE 40P01`, `psycopg.errors.DeadlockDetected`) occurs when two or more concurrent transactions hold row or table locks that the other transaction needs in order to proceed, forming a circular wait graph. PostgreSQL's deadlock detector checks after `deadlock_timeout` (default `1s`) and aborts one of the transactions so the others can continue. In `inventory-service`, deadlocks most commonly surface during concurrent order reservations, bulk stock updates, and multi-row `UPDATE` / `SELECT ... FOR UPDATE` operations executed in inconsistent lock orders.

## Symptoms & Log Signatures
Under concurrent checkout or warehouse sync bursts, users experience intermittent 500 errors or failed stock reservations while low-concurrency tests pass cleanly. `inventory-service` emits `ERROR` logs with `error_code: "ERR_PG_DEADLOCK"` or `"SQLSTATE_40P01"`, accompanied by messages such as `DeadlockDetected: deadlock detected; Process 18421 waits for ShareLock on transaction 992104; blocked by process 18435`. Stack traces show SQLAlchemy `flush()` or `commit()` failing inside `InventoryReservationService.reserve_items`.

## Root Causes
1. **Inconsistent Row Locking Order Across Transactions:** Transaction A locks `sku_id = 101` then `sku_id = 205`, while Transaction B locks `sku_id = 205` then `sku_id = 101` because cart items were iterated in unsorted client order.
2. **Unindexed Foreign Keys During Parent Updates/Deletes:** Updating or deleting parent rows without an index on child foreign-key columns causes broader table/index scans and unexpected lock contention.
3. **Long Transactions Performing Multi-Step Writes & External Calls:** Holding row locks (`SELECT ... FOR UPDATE`) while making HTTP calls or performing slow calculations widens the overlap window for circular lock waits.
4. **Missing Retry Logic on Transient Serialization/Deadlock Errors:** Because PostgreSQL intentionally aborts one victim transaction to resolve a deadlock, services without bounded idempotent retries immediately surface 500s to end users.

## Diagnostic Commands
Inspect PostgreSQL server logs around the failure timestamp (`log_lock_waits = on` logs detailed `DETAIL: Process X waits for...` context) and check current lock waits:

```sql
SELECT blocked.pid AS blocked_pid,
       blocked.query AS blocked_query,
       blocking.pid AS blocking_pid,
       blocking.query AS blocking_query,
       now() - blocked.query_start AS wait_duration
FROM pg_stat_activity blocked
JOIN pg_locks bl ON bl.pid = blocked.pid AND NOT bl.granted
JOIN pg_locks kl ON kl.locktype = bl.locktype
  AND kl.database IS NOT DISTINCT FROM bl.database
  AND kl.relation IS NOT DISTINCT FROM bl.relation
  AND kl.tuple IS NOT DISTINCT FROM bl.tuple
  AND kl.pid <> bl.pid
JOIN pg_stat_activity blocking ON blocking.pid = kl.pid
WHERE blocked.datname = 'support_platform';
```

## Step-by-Step Remediation
1. **Enforce Deterministic Canonical Lock Ordering:** Before issuing `SELECT ... FOR UPDATE` or batch `UPDATE` statements on multiple SKUs/accounts, sort target IDs ascending (`sorted(item_ids)`) so every transaction acquires locks in the exact same order.
2. **Add Bounded Retry on `DeadlockDetected` (`40P01`):** Wrap atomic reservation transactions in a clean retry helper (up to 3 attempts with short jittered backoff `20ms–100ms`) that rolls back the failed session before retrying.
3. **Keep Write Transactions Short & Single-Purpose:** Pre-compute payloads and execute external calls before opening the locking transaction.
4. **Index All Foreign Keys & Lock Narrowly:** Verify indexes exist on foreign-key columns and use `FOR NO KEY UPDATE` or `SKIP LOCKED` where queue/worker semantics allow.

## Prevention
Enable `log_lock_waits = on` in PostgreSQL configuration to detect lock contention before deadlocks escalate, add concurrency stress tests in CI that reserve overlapping sorted/unsorted SKU lists in parallel threads, and alert on `pg_stat_database.deadlocks` rate increases.
