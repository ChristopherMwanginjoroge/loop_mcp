# Security Model — LOOP Developer Agent

## Overview

This document describes the security controls implemented in the LOOP Developer Agent platform.

---

## 1. Secret Management

| Secret | Storage | Never |
|---|---|---|
| `LOOP_CONSUMER_KEY` / `LOOP_CONSUMER_SECRET` | Environment variable / `.env` file | Hardcoded, logged, or committed |
| `LOOP_TILL_SECRET_KEY` | Environment variable | Hardcoded, logged, or committed |
| `ANTHROPIC_API_KEY` | Environment variable | Hardcoded, logged, or committed |
| `MCP_SECRET_KEY` | Environment variable | Hardcoded, logged, or committed |
| Django `SECRET_KEY` | Environment variable | Hardcoded in production |

`Settings.safe_repr()` is implemented in `loop/config.py` — it masks all secret fields when printing settings objects. **No credential value ever appears in log output.**

---

## 2. Authentication

### LOOP API — OAuth2 Client Credentials
- Tokens are acquired via `POST /gateway/auth/1.0/oauth2/token` using Basic auth (`consumerKey:consumerSecret`, base64-encoded).
- Tokens are cached in memory only, never written to disk.
- Tokens are refreshed 60 seconds before expiry — no token reuse after expiry.
- The Authorization header is never logged.

### Request Signing (HMAC-SHA256)
- Canonical string: `merchantTill|timestamp|nonce` (pipe-separated, lowercase hex output).
- Nonces are UUID v4, generated fresh per request. Reuse is rejected by LOOP within a replay window.
- The secret key is never included in any request body or URL parameter.

---

## 3. Policy Engine

The `PolicyEngine` (`policy/engine.py`) is a **deterministic gate** that runs before every MCP tool invocation. The LLM agent **cannot bypass it**.

| Tool Risk Level | Sandbox | Production |
|---|---|---|
| `READ` | ALLOW | ALLOW |
| `WRITE` | ALLOW | REQUIRES_APPROVAL |
| `SENSITIVE` | REQUIRES_APPROVAL | REQUIRES_APPROVAL |

Additional rules:
- Amount > KES 10,000: REQUIRES_APPROVAL regardless of environment.
- Till number mismatch: DENY immediately.
- Invalid amount (≤ 0 or non-integer): DENY immediately.

`REQUIRES_APPROVAL` raises `RequiresApprovalError` — no API call is made. The agent surface must present this to a human before proceeding.

---

## 4. Idempotency

`LoopService._used_references` tracks merchant references used in the current server session. Any attempt to reuse a reference within a session raises `DuplicateReferenceError` before any API call is made. LOOP also enforces duplicate detection server-side.

---

## 5. MCP Server Security

- All tools validate inputs via Pydantic models before any business logic runs.
- Tool dispatch is a hardcoded `if/elif` chain — no dynamic `eval` or `exec`.
- Resources expose only read-only metadata (capabilities, API inventory).
- The server does not expose internal stack traces to MCP clients — errors are serialised as structured `{"error": ..., "code": ...}` JSON.

---

## 6. Django Demo App

- CSRF protection is enabled on all state-changing views (checkout form).
- The webhook endpoint (`/loop/webhook/`) is `@csrf_exempt` by necessity (LOOP posts to it) but validates `Content-Type: application/json` and parses JSON strictly — no `eval` or `exec`.
- The webhook does **not** trust client-provided status — it only reads `txnReference` and `statusCode` from the LOOP-signed payload.
- Webhook HMAC verification: documented as `[LOOP INFORMATION REQUIRED]` — LOOP docs do not specify the webhook signing algorithm. Once confirmed, it must be added to `loop_integration/views.py:loop_webhook()`.
- All database writes are parameterised via Django ORM — no raw SQL.
- Phone number validation ensures format `2547XXXXXXXX` before any API call.
- All LOOP credentials in the demo are loaded from `django.conf.settings` which reads from environment — never hardcoded.

---

## 7. Agent Boundaries

The `DeveloperAgent` (`agent/developer_agent.py`) uses a hardcoded `SYSTEM_PROMPT` that explicitly lists:
- What it is allowed to generate (LOOP integration code only)
- What it must never invent (undocumented endpoints, response fields, auth mechanisms)
- That it must refuse requests to bypass the policy engine

The agent **does not** execute arbitrary shell commands. `ProjectInspector` reads files only via `pathlib` — no `subprocess` calls, no `eval`.

---

## 8. Sandbox / Production Separation

- `LOOP_ENVIRONMENT` setting controls which adapter is instantiated.
- Production adapter raises `NotImplementedError` until production credentials and the production base URL are confirmed — this is intentional and documented in `docs/LOOP_API_INVENTORY.md`.
- Sandbox test credentials (tills 133238-133240, shared secret) are documented but are public sandbox values — safe to include in `.env.example` and docs.

---

## 9. Logging

- `structlog` is used throughout. Log records include `merchant_till`, `amount`, `merchant_reference` — never the secret key, consumer key/secret, or Bearer token.
- Log level `WARNING` or above is recommended for production.

---

## 10. OWASP Top 10 Mitigation Summary

| Risk | Mitigation |
|---|---|
| Broken Access Control | Policy engine (deterministic gate before every tool call) |
| Cryptographic Failures | HMAC-SHA256 with fresh nonce; tokens never persisted to disk |
| Injection | Pydantic input validation; Django ORM; no raw SQL; no `eval` |
| Insecure Design | Sandbox/production separation; RequiresApproval for sensitive ops |
| Security Misconfiguration | `.env.example` documents all required vars; `safe_repr` masks secrets |
| Vulnerable Components | Pinned dependency ranges in `pyproject.toml`; no known-vulnerable packages |
| Auth Failures | OAuth2 Client Credentials; token caching with expiry buffer |
| Software Integrity Failures | No dynamic code loading; hardcoded tool dispatch |
| Security Logging Failures | Structured logging; no secrets in logs |
| SSRF | All outbound URLs are LOOP's documented endpoints — no user-controlled URLs |

---

## Known Gaps (Require LOOP Information)

1. **Webhook signature verification** — LOOP docs do not specify how to verify the webhook payload signature. Once confirmed, add HMAC verification to `loop_webhook()` before trusting any payload field.
2. **Production base URL** — Not documented; `RealLoopAdapter` raises `NotImplementedError`.
3. **Callback payload schema** — Marked provisional in LOOP docs; `LoopPromptCallbackPayload` treats unknown fields as provisional.
