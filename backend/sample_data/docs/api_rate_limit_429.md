# API Rate Limit 429 & Throttling Troubleshooting Guide

**Category:** runbook
**Service:** webhook-dispatcher
**Error Codes:** ERR_RATE_LIMIT_429, TOO_MANY_REQUESTS
**Tags:** rate-limiting, 429, backoff, webhooks, throttling

## Overview
`webhook-dispatcher` delivers outbound event notifications to customer endpoints and upstream partner APIs, while inbound edge rate limiters protect platform APIs from burst traffic. When request rates exceed token-bucket or sliding-window quotas, either our edge gateway or a downstream provider returns HTTP `429 Too Many Requests` (`ERR_RATE_LIMIT_429`). Without proper `Retry-After` handling, exponential backoff, and jitter, retries amplify traffic spikes into prolonged outages or webhook delivery dead-lettering.

## Symptoms & Log Signatures
Tenants report delayed webhook deliveries or bursts of HTTP 429 failures during batch imports and scheduled sync jobs. `webhook-dispatcher` logs emit `WARN` and `ERROR` JSON payloads containing `error_code: "ERR_RATE_LIMIT_429"` or `"TOO_MANY_REQUESTS"`, with messages like `Downstream endpoint returned 429 Too Many Requests (Retry-After: 30s)` or `Rate limiter bucket exhausted for tenant_id=cust_8841`. Dead-letter queue depth rises sharply when max retry attempts are exhausted in rapid succession without respecting `Retry-After`.

## Root Causes
1. **Missing Exponential Backoff with Jitter:** Workers retrying failed 429 deliveries immediately or on a fixed 1-second interval create a thundering herd that keeps the rate limiter permanently tripped.
2. **Ignoring `Retry-After` Response Headers:** Downstream SaaS APIs (Slack, GitHub, Salesforce, Stripe) include `Retry-After` or `X-RateLimit-Reset` headers; ignoring them causes repeated penalty lockouts.
3. **Shared IP / Global Bucket Exhaustion:** Multiple tenants dispatching webhooks simultaneously through a single NAT gateway IP or shared API key exhaust a per-IP or per-app global quota.
4. **Runaway Retry Loops or Webhook Event Storms:** A bulk import emitting 50,000 events per minute without per-tenant concurrency limits overwhelms both internal Redis rate limiters and customer webhook receivers.

## Diagnostic Commands
Inspect rate-limit rejection counters, active queue depth, and top offending tenant IDs or target domains:

```bash
redis-cli -h redis-primary.internal --scan --pattern "ratelimit:*" | head -n 20
kubectl logs -l app=webhook-dispatcher -n production --tail=300 | grep "ERR_RATE_LIMIT_429"
```

Review `Retry-After` headers and tenant concurrency metrics to determine whether throttling is occurring at our inbound API gateway or at an outbound customer/partner endpoint.

## Step-by-Step Remediation
1. **Pause or Throttle Burst Tenant Queues:** Temporarily cap per-tenant worker concurrency (`MAX_CONCURRENT_DELIVERIES_PER_TENANT=5`) for noisy tenants so other customers' webhook deliveries are unaffected.
2. **Honor `Retry-After` & Apply Full Jitter Backoff:** Update retry scheduling to parse `Retry-After` (seconds or HTTP-date) as the minimum delay floor, falling back to `min(cap, base * 2^attempt) * random(0.5, 1.0)`.
3. **Replay Dead-Lettered Webhooks Gradually:** Drain the dead-letter queue using a token-bucket rate limiter (e.g., 20 events/sec per destination host) rather than dumping all messages back into the live queue at once.
4. **Verify Internal Rate-Limit Tier Config:** If an enterprise customer legitimately hit an inbound API tier cap during migration, confirm account tier settings before raising their Redis token-bucket quota.

## Prevention
Implement per-tenant isolated queues (fair queuing) in `webhook-dispatcher`, require exponential backoff with jitter on all HTTP client wrappers, and configure alerts when 429 responses exceed 2% of outbound webhook attempts over a 5-minute window.
