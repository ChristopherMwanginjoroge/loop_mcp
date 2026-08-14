# Human Input Required

This document lists every configuration value, credential, and decision
that only a human developer/operator can supply. The LOOP Developer Agent
cannot invent or guess these values.

**Source:** Official LOOP sandbox documentation at https://sandbox.loop.co.ke/devportal/docs/loop-api  
**Last Updated:** 2026-08-14

---

## Checklist

| # | Item | Status | Stage |
|---|---|---|---|
| 1 | LOOP Developer Portal Account | [ ] | Before anything |
| 2 | LOOP Application (Consumer Key + Secret) | [ ] | Before API calls |
| 3 | LOOP Merchant Till Number | [ ] | Before payment operations |
| 4 | LOOP Till Secret Key | [ ] | Before signed requests |
| 5 | Webhook Callback URL | [ ] | Before async operations |
| 6 | Database URL (PostgreSQL) | [ ] | Before running API |
| 7 | MCP Server JWT Secret | [ ] | Before running MCP |

---

## Item 1: LOOP Developer Portal Account

**WHAT:**  
An account on the LOOP sandbox developer portal at https://sandbox.loop.co.ke/devportal

**WHY:**  
Required to create an Application and generate API credentials (Consumer Key and Consumer Secret).

**WHERE TO OBTAIN:**  
Visit https://sandbox.loop.co.ke/devportal and register for a sandbox developer account.

**WHERE TO CONFIGURE:**  
Not stored in the application. Used only to generate credentials (Items 2–4).

**WHEN:**  
Before any other step. All other credentials depend on having a portal account.

**SECURITY:**  
Protect your portal login credentials with a strong password and MFA if available.

---

## Item 2: Consumer Key and Consumer Secret

**WHAT:**  
OAuth 2.0 client credentials issued by the LOOP developer portal.

- `LOOP_CONSUMER_KEY` — The Consumer Key (also called Client ID)
- `LOOP_CONSUMER_SECRET` — The Consumer Secret (also called Client Secret)

**WHY:**  
Used to obtain a Bearer access token via the OAuth 2.0 Client Credentials flow.  
The token is required for every API call except the token endpoint itself.

**Authentication mechanism (from official docs):**
```
Base64(consumerKey:consumerSecret)
→ Authorization: Basic <encoded>
→ POST /gateway/auth/1.0/oauth2/token
→ grant_type=client_credentials
→ receives: access_token (Bearer)
```

**WHERE TO OBTAIN:**  
Developer Portal → Your Application → Sandbox Keys → Generate Keys

**WHERE TO CONFIGURE:**  
`.env` file (local development):
```
LOOP_CONSUMER_KEY=your_consumer_key_here
LOOP_CONSUMER_SECRET=your_consumer_secret_here
```

Production: Use a secret manager (AWS Secrets Manager, GCP Secret Manager, HashiCorp Vault, etc.).

**WHEN:**  
At initial setup, before making any authenticated API call.

**SECURITY:**  
- Never commit to Git
- Never log or expose in error messages
- Never include in client-side code
- Never include in MCP tool descriptions or agent prompts
- Rotate if compromised
- Add `.env` to `.gitignore`

---

## Item 3: Merchant Till Number

**WHAT:**  
`LOOP_MERCHANT_TILL` — The till number associated with your merchant account.

**WHY:**  
Required for all payment and payout operations:
- Used as the source till for payments
- Used in the HMAC-SHA256 signing canonical string
- Identifies which till to query in transaction history/inquiry

**Sandbox Test Values (from official docs — for testing only):**  
Tills `133238`, `133239`, `133240` share a single sandbox secret key.  
These are provided in the documentation for testing and can be used with the shared sandbox secret.

**WHERE TO OBTAIN:**  
- Sandbox: Available in the developer portal, or use documented test tills 133238/133239/133240
- Production: Issued by LOOP at merchant onboarding (Merchant Portal)

**WHERE TO CONFIGURE:**  
```
LOOP_MERCHANT_TILL=133239
```

**WHEN:**  
Before any payment, payout, or transaction inquiry operation.

**SECURITY:**  
The till number is not secret itself, but it must be accurate. A wrong till number routes payments incorrectly.

---

## Item 4: Till Secret Key

**WHAT:**  
`LOOP_TILL_SECRET_KEY` — The HMAC signing secret for your merchant till.

**WHY:**  
Required to sign every API request. The LOOP gateway verifies this signature before processing any request.

**Signing algorithm (from official docs):**
```python
import hmac, hashlib, uuid
from datetime import datetime, timezone

canonical = f"{merchantTill}|{timestamp}|{nonce}"
signature = hmac.new(
    secret_key.encode("utf-8"),
    canonical.encode("utf-8"),
    hashlib.sha256
).hexdigest()  # lowercase hex
```

**Sandbox Test Value (from official docs — for testing only):**  
`hyqd7bwMr9Kv-C5PW4n7uF4TiMnMp_hyvyhYYkYlcU8`  
(Shared across sandbox tills 133238, 133239, 133240)

**WHERE TO OBTAIN:**  
- Sandbox: Provided in developer portal documentation (above value for test tills)
- Production: Issued to your till at merchant onboarding — Merchant Portal

**WHERE TO CONFIGURE:**  
```
LOOP_TILL_SECRET_KEY=your_till_secret_key_here
```

**WHEN:**  
Before any signed API request (all APIs except token generation).

**SECURITY:**  
- This is the most sensitive credential in the system
- Never log it, transmit it in requests, or expose it anywhere
- Treat as a cryptographic key — rotate if compromised
- Store in `.env` locally; use secret manager in production
- The LOOP documentation explicitly states: "never commit a secret key to source control or ship it in client-side code"

---

## Item 5: Webhook Callback URL

**WHAT:**  
`LOOP_WEBHOOK_CALLBACK_URL` — The public HTTPS URL on your server where LOOP sends asynchronous payment outcomes.

**Required for:**  
- Mpesa Prompt (STK Push) — `callBackUrl` in request
- LOOP Prompt (RTP) — `callBackUrl` in request

**WHY:**  
For async payment flows (STK Push, LOOP Prompt), the synchronous API response only confirms the request was accepted — not that the customer paid. The actual payment outcome is delivered asynchronously via a POST to this URL.

**Requirements (from official docs):**
- Must be an absolute HTTPS URL (not HTTP)
- Must be publicly reachable from LOOP servers
- Must respond with HTTP 2xx quickly
- Must be idempotent — LOOP may POST the same event multiple times

**Example format:**
```
https://api.your-domain.com/webhooks/loop/callback
```

**For local development:**  
Use a tunneling tool (e.g., ngrok) to expose a local port:
```
ngrok http 8000
→ LOOP_WEBHOOK_CALLBACK_URL=https://abc123.ngrok.io/webhooks/loop/callback
```

**WHERE TO CONFIGURE:**  
```
LOOP_WEBHOOK_CALLBACK_URL=https://your-domain.com/webhooks/loop/callback
```

**WHEN:**  
Before using Mpesa Prompt or LOOP Prompt. Not needed for synchronous payment APIs.

**SECURITY:**  
- Always HTTPS — never plain HTTP
- Validate incoming webhook payloads before processing
- [LOOP INFORMATION REQUIRED: Whether LOOP signs webhook payloads and how to verify the signature]
- Process quickly and respond 2xx; do heavy processing asynchronously

---

## Item 6: PostgreSQL Database URL

**WHAT:**  
`DATABASE_URL` — Connection string for the PostgreSQL database.

**Example format:**
```
postgresql://user:password@localhost:5432/loop_dev
```

**WHY:**  
The application uses PostgreSQL to store:
- Developer accounts and applications
- Audit logs (every API call, policy decision, result)
- Payment records
- Transaction records
- Agent sessions
- Test run results
- Idempotency keys

**WHERE TO CONFIGURE:**  
```
DATABASE_URL=postgresql://loop_user:loop_password@localhost:5432/loop_dev
```

For Docker Compose, this is set automatically in `docker-compose.yml`.

**WHEN:**  
Before starting the API server.

**SECURITY:**  
- Use a strong, unique password
- Never use default `postgres` password in production
- Restrict database user permissions to required operations only
- Use SSL for database connections in production (`?sslmode=require`)

---

## Item 7: MCP Server Secret (JWT)

**WHAT:**  
`MCP_SECRET_KEY` — A secret key used to sign MCP session tokens and secure agent-to-server communication.

**WHY:**  
Prevents unauthorized agents or systems from calling the MCP server.

**WHERE TO CONFIGURE:**  
```
MCP_SECRET_KEY=<generate with: python3 -c "import secrets; print(secrets.token_hex(32))">
```

**WHEN:**  
Before running the MCP server.

**SECURITY:**  
- Generate with a cryptographically secure random generator
- Minimum 256 bits (32 bytes) of entropy
- Rotate periodically

---

## Environment Variable Summary

Below is the complete `.env.example` with all human-supplied values:

```bash
# ================================================================
# LOOP API Configuration
# ================================================================

# OAuth 2.0 credentials from Developer Portal → Application → Sandbox Keys
LOOP_CONSUMER_KEY=
LOOP_CONSUMER_SECRET=

# Merchant till number (sandbox: 133238, 133239, or 133240 for testing)
LOOP_MERCHANT_TILL=

# HMAC signing secret for the merchant till
# (sandbox test value is in official docs; production value from Merchant Portal)
LOOP_TILL_SECRET_KEY=

# Environment: sandbox or production
LOOP_ENVIRONMENT=sandbox

# Base URLs (do not modify for sandbox)
LOOP_API_BASE_URL=https://sandbox.loop.co.ke/gateway
LOOP_AUTH_URL=https://sandbox.loop.co.ke/gateway/auth/1.0/oauth2/token

# Webhook callback URL for async payment results (must be public HTTPS)
LOOP_WEBHOOK_CALLBACK_URL=https://your-domain.com/webhooks/loop/callback

# ================================================================
# Database
# ================================================================
DATABASE_URL=postgresql://loop_user:loop_password@localhost:5432/loop_dev

# ================================================================
# MCP Server
# ================================================================
MCP_SECRET_KEY=

# ================================================================
# Application
# ================================================================
APP_ENV=development
APP_PORT=8000
MCP_PORT=8001
LOG_LEVEL=INFO
```

---

## Items That Cannot Be Provided Without LOOP

The following items are not documented and require direct engagement with the LOOP team:

| Item | Status |
|---|---|
| Production API base URL | [LOOP INFORMATION REQUIRED] |
| Webhook signature verification method | [LOOP INFORMATION REQUIRED] |
| Supported transaction amount limits (min/max) | [LOOP INFORMATION REQUIRED] |
| Rate limits beyond "Unlimited" policy | [LOOP INFORMATION REQUIRED] |
| Token revocation endpoint | [LOOP INFORMATION REQUIRED] |
| Mpesa Prompt sandbox-specific till numbers | [LOOP INFORMATION REQUIRED] |
| LOOP Prompt sandbox credentials | [LOOP INFORMATION REQUIRED] |
| Merchant onboarding process for production | [LOOP INFORMATION REQUIRED] |
| Production Merchant Portal URL | [LOOP INFORMATION REQUIRED] |
| Any refund/reversal API | [LOOP INFORMATION REQUIRED] |
| Balance inquiry API | [LOOP INFORMATION REQUIRED] |
| Settlement reporting API | [LOOP INFORMATION REQUIRED] |
