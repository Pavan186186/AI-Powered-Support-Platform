# Upstream 502 Bad Gateway Troubleshooting Guide

**Category:** runbook
**Service:** api-gateway
**Error Codes:** ERR_UPSTREAM_502, ERR_BAD_GATEWAY
**Tags:** nginx, envoy, gateway, keepalive, 502, upstream

## Overview
`api-gateway` (NGINX / Envoy ingress layer) returns HTTP 502 Bad Gateway whenever it forwards an HTTP request to a backend microservice and receives a malformed response, an unexpected TCP RST/FIN before headers arrive, or a connection refused error. Unlike 504 Gateway Timeout (where the upstream simply takes too long), a 502 typically signals an active connection drop, keepalive race condition, oversized response header buffer, or an upstream worker crash mid-request.

## Symptoms & Log Signatures
Clients receive HTTP `502 Bad Gateway` immediately or within milliseconds of submitting a request, especially under moderate load or right after rolling deployments. `api-gateway` logs emit `ERROR` records with `error_code: "ERR_UPSTREAM_502"` or `"ERR_BAD_GATEWAY"` and messages like `upstream prematurely closed connection while reading response header from upstream` or `recv() failed (104: Connection reset by peer) while reading response header from upstream`. Upstream pods may show zero corresponding error logs if the socket closed before the application handler executed, or show `SIGSEGV` / unhandled worker exit in container stderr.

## Root Causes
1. **HTTP Keepalive Timeout Race Condition:** When `api-gateway` keeps idle connections open longer than the upstream ASGI/WSGI server's keepalive timeout (e.g., NGINX `keepalive_timeout 65s` vs. Uvicorn `--timeout-keep-alive 5s`), the gateway reuses a pooled socket at the exact millisecond the upstream closes it, triggering a 502.
2. **PreStop Drain Missing During Rolling Deploys:** Kubernetes removes a terminating pod from Endpoints asynchronously while kube-proxy/iptables updates propagate; if the app shuts down immediately on `SIGTERM` without a `preStop: sleep 10` hook, in-flight requests hit closed sockets.
3. **Response Header Buffer Overflow:** Returning large JWTs, cookies, or `Set-Cookie` headers exceeding NGINX `proxy_buffer_size 4k` produces `upstream sent too big header while reading response header`.
4. **Upstream Worker Crash or Port Mismatch:** FastAPI/Gunicorn workers crashing on startup or OOM mid-request immediately tear down open TCP connections.

## Diagnostic Commands
Inspect `api-gateway` upstream error breakdown, pod readiness transitions, and keepalive configurations:

```bash
kubectl logs -l app=api-gateway -n production --tail=200 | grep -i "502\|upstream"
kubectl get endpoints <target-service> -n production -o wide
```

Compare `keepalive_timeout` in the gateway config against the upstream server (`uvicorn --timeout-keep-alive` or `gunicorn --keepalive`). Verify `proxy_buffer_size` and `proxy_buffers` if 502s occur exclusively on authenticated endpoints with large session cookies.

## Step-by-Step Remediation
1. **Align Keepalive Timeouts:** Ensure upstream server keepalive timeout is strictly **greater** than the gateway/ALB idle timeout (for example, set Uvicorn `--timeout-keep-alive 75` when NGINX/ALB idle timeout is `60s`).
2. **Add Graceful Shutdown Drain Hooks:** Add a Kubernetes `lifecycle.preStop` hook (`sleep 10`) and configure `terminationGracePeriodSeconds: 45` on upstream deployments so existing connections drain cleanly before the server closes its listening socket.
3. **Increase Proxy Header Buffers (If Header Overflow):** Set `proxy_buffer_size 16k;` and `proxy_buffers 4 32k;` in the gateway configuration if logs indicate `upstream sent too big header`.
4. **Enable Idempotent Retries for Safe Methods:** Configure Envoy/NGINX `proxy_next_upstream error timeout http_502` strictly for idempotent `GET`/`HEAD` requests to mask transient pod termination races.

## Prevention
Standardize deployment templates with `preStop` drain delays and keepalive timeout ratios (`upstream_keepalive > gateway_idle + 15s`), and run canary rollouts under synthetic traffic while asserting zero 502 spikes before full promotion.
