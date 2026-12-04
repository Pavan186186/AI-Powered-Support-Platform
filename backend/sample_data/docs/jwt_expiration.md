# JWT Expiration & Token Validation Failure Runbook

**Category:** runbook
**Service:** auth-api
**Error Codes:** ERR_AUTH_JWT_EXPIRED, ERR_TOKEN_INVALID
**Tags:** jwt, authentication, clock-skew, jwks, oauth2

## Overview
`auth-api` issues and verifies RS256 JSON Web Tokens (JWTs) used across all microservices and client applications. When access tokens expire prematurely, fail signature checks, or fail `nbf`/`exp` claim validation, users experience sudden 401 Unauthorized logouts and background mobile/web SDK retries fail. This runbook helps support and SRE teams distinguish normal client token expiration from systemic clock skew, JWKS key-rotation mismatches, and broken refresh-token flows.

## Symptoms & Log Signatures
Customer tickets report "unexpectedly logged out every few minutes" or "API returns 401 right after login." Application logs on `auth-api` record `WARN` and `ERROR` entries with `error_code: "ERR_AUTH_JWT_EXPIRED"` or `"ERR_TOKEN_INVALID"`. Representative log messages include `Signature has expired: exp=1733320200, now=1733320512` and `InvalidSignatureError: key kid=auth-key-2026-12 not found in JWKS cache`. If a specific availability zone has NTP drift, errors cluster around particular worker hosts rather than affecting all users uniformly.

## Root Causes
1. **Host Clock Skew (NTP Drift):** If an `auth-api` signing node or verifying gateway drifts ahead or behind UTC by more than the configured `leeway` (commonly 30 seconds), freshly minted tokens fail `nbf` (not-before) or `exp` checks immediately.
2. **JWKS Rotation Without Overlapping Cache Window:** Rotating the RSA signing key in `auth-api` without publishing the new public key in `/.well-known/jwks.json` ahead of time — or aggressive downstream JWKS caching without `kid`-miss refresh — causes `ERR_TOKEN_INVALID` across downstream services.
3. **Broken Client Refresh Token Race Condition:** Single-page applications making concurrent API requests upon token expiration can trigger simultaneous refresh-token rotations; if single-use refresh tokens revoke the token family on concurrent reuse, subsequent requests fail with 401.
4. **Misconfigured `JWT_ACCESS_TTL_SECONDS` Environment Variable:** A deployment accidentally setting TTL in minutes vs. seconds (e.g., `15` instead of `900`) causes tokens to expire in 15 seconds.

## Diagnostic Commands
Inspect decoded JWT headers and claims (without trusting unverified payloads in production code) and check NTP synchronization across nodes:

```bash
timedatectl status
chronyc tracking
curl -sS https://auth.internal/.well-known/jwks.json | jq '.keys[].kid'
```

Inspect `auth-api` environment configuration for `JWT_ACCESS_TTL_SECONDS`, `JWT_CLOCK_SKEW_LEEWAY_SECONDS`, and `ACTIVE_SIGNING_KID`. Correlate `ERR_AUTH_JWT_EXPIRED` log timestamps against the token `iat` and `exp` claims if present in sanitized debug fields.

## Step-by-Step Remediation
1. **Verify Key Rotation & JWKS Propagation:** Confirm the active signing `kid` exists in `/.well-known/jwks.json` alongside the previous public key. Clear or reload downstream API gateway JWKS caches if they do not automatically refetch on unknown `kid`.
2. **Fix NTP Clock Skew:** Restart `chronyd` or `systemd-timesyncd` on any node showing offset > 500ms, and temporarily increase `JWT_CLOCK_SKEW_LEEWAY_SECONDS` from `10` to `30` during recovery.
3. **Correct TTL Configuration:** If `JWT_ACCESS_TTL_SECONDS` was misconfigured in a recent deploy, restore the standard value (`900` seconds for access tokens) and roll the `auth-api` deployment.
4. **Handle Refresh Token Grace Window:** Enable a short 10-second idempotency grace window for rotated refresh tokens so concurrent browser tabs refreshing simultaneously do not revoke active user sessions.

## Prevention
Monitor NTP clock offset across all cluster nodes (alert at > 100ms drift), require two-phase JWKS key rotation (publish public key 24 hours before activating private signing key), and add startup config assertions ensuring `JWT_ACCESS_TTL_SECONDS >= 300`.
