# LOOP API Inventory

**Documentation Source:** https://sandbox.loop.co.ke/devportal/docs/loop-api  
**Portal:** WSO2 API Manager — LOOP Developer Portal  
**Inventory Date:** 2026-08-14  
**Documentation Version:** As retrieved 2026-08-14 from WSO2 devportal v3 API  
**Environment:** Sandbox (`https://sandbox.loop.co.ke`)  
**Total APIs Discovered:** 11

---

## Overview of Available APIs

| # | API Name | Display Name | Context Path | Version | Status | Category |
|---|---|---|---|---|---|---|
| 1 | Authorisation | Authorisation | `/auth` | 1.0 | PUBLISHED | AUTH |
| 2 | LOOP Prompt | LOOP Prompt | `/loop-prompt` | 2 | PROTOTYPED | COLLECTIONS |
| 3 | Merchant Transaction Inquiry | Transaction Status Inquiry | `/transaction-inquiry` | 1.0.0 | PUBLISHED | TRANSACTIONS |
| 4 | MerchantTransactionHistory | Transaction History | `/transaction-history` | 1.0.0 | PUBLISHED | TRANSACTIONS |
| 5 | Mpesa Prompt | LOOP M-Pesa Prompt | `/mpesa-prompt` | 2.0 | PUBLISHED | COLLECTIONS |
| 6 | Pay to LOOP till | Pay to LOOP till | `/pay-to-looptill` | 1.0 | PUBLISHED | PAYMENTS |
| 7 | Pay to M-Pesa Till | Pay to M-Pesa Till | `/pay-to-mpesa-till` | 1.0 | PUBLISHED | PAYMENTS |
| 8 | Pay To Paybill | Pay To M-Pesa Paybill | `/pay-to-paybill` | 1.0 | PUBLISHED | PAYMENTS |
| 9 | Send Money - Loop | Send Money - Loop | `/send-money-loop` | 1.0 | PUBLISHED | PAYMENTS |
| 10 | Send Money - M-Pesa | Send Money - M-Pesa | `/send-money-mpesa` | 1.0 | PUBLISHED | PAYMENTS |
| 11 | Send Money Pesalink | Send Money - Pesalink | `/send-money-pesalink` | 1.0 | PUBLISHED | PAYMENTS |

---

## Authentication Architecture

All LOOP APIs use **OAuth 2.0 Client Credentials** grant type.

### Token Acquisition

**Endpoint:** `POST https://sandbox.loop.co.ke/gateway/auth/1.0/oauth2/token`  
**Protocol:** HTTP Basic Authentication over TLS

**Steps:**
1. Obtain Consumer Key and Consumer Secret from Developer Portal → Application → Sandbox Keys → Generate Keys
2. Concatenate: `consumerKey:consumerSecret`
3. Base64-encode the concatenated string
4. POST to token endpoint with `Authorization: Basic <encoded>` header
5. Body: `grant_type=client_credentials` (form-urlencoded)
6. Use returned `access_token` as `Authorization: Bearer <token>` on all protected API calls
7. Token expires in `expires_in` seconds (documented example: 3600 seconds = 1 hour)
8. Obtain a fresh token before expiry — an expired token is rejected before signature verification

### Payload Signing (HMAC-SHA256)

All APIs except Authorisation require **request signing**.

**Algorithm:** HMAC-SHA256, output as lowercase hex (NOT Base64)

**Canonical String (most APIs):**
```
merchantTill|timestamp|nonce
```

**Canonical String (Mpesa Prompt / STK Push only):**
```
tillNo|timestamp|nonce
```

**Rules:**
- Pipe-joined (`|`), no whitespace
- `timestamp`: ISO-8601 UTC, format `yyyy-MM-ddTHH:mm:ssZ`, second precision, generated at request time
- `nonce`: UUID v4, lowercase, fresh per request (including retries)
- `signature`: lowercase hex HMAC-SHA256 digest (not Base64, not uppercase)
- Timestamp outside accepted replay window → request rejected
- Reused nonce within replay window → request rejected

**Verified Test Vector (from official documentation):**
```
Secret Key:   hyqd7bwMr9Kv-C5PW4n7uF4TiMnMp_hyvyhYYkYlcU8
merchantTill: 133239
timestamp:    2026-07-21T08:47:12Z
nonce:        c2a91b7e-4d05-4f8a-a3c6-9e1f5d7b2a48
→ signature:  8b48798149f4f71095dabbeea88c116730fb56f18c90970b39d992442f9561c9
```

---

## Sandbox Test Credentials

The following credentials are provided explicitly in the official LOOP sandbox documentation for testing purposes.

| Merchant Till | Secret Key | Status |
|---|---|---|
| 133238 | `hyqd7bwMr9Kv-C5PW4n7uF4TiMnMp_hyvyhYYkYlcU8` | Active |
| 133239 | `hyqd7bwMr9Kv-C5PW4n7uF4TiMnMp_hyvyhYYkYlcU8` | Active |
| 133240 | `hyqd7bwMr9Kv-C5PW4n7uF4TiMnMp_hyvyhYYkYlcU8` | Active |

**Notes:**
- All three sandbox tills share a single sandbox secret key
- Any till not in this list is rejected with `statusCode: 401`
- Consumer Key and Consumer Secret must be obtained from the Developer Portal after registration — they are NOT included in the public documentation

---

## Response Envelope Pattern

All LOOP APIs follow the same envelope:

```json
{
  "statusCode": 200,
  "message": "service process accepted",
  "data": { ... }
}
```

**Critical:** The gateway returns **HTTP 200** for virtually all outcomes — both successes and handled failures. Branch on the `statusCode` field **inside the response body**, not the HTTP status line.

**Exception:** HTTP 504 (Gateway Timeout) is a genuine non-200 HTTP response carrying a `request_id`.

| statusCode | Meaning |
|---|---|
| 200 | Success |
| 400 | Bad request (invalid params, expired/future timestamp, reused nonce, wrong field placement) |
| 401 | Unauthorized (invalid till, bad signature, expired token) |
| 404 | Duplicate reference (txnReference already used) |
| 503 | Service unavailable (prompt could not be delivered) |

`data` is an empty object `{}` on every non-200 `statusCode`.

---

## API 1: Authorisation

**Category:** AUTH  
**API Name:** Authorisation  
**Display Name:** Authorisation  
**API ID (Portal):** f01e7992-1132-4869-b67e-f3798373537a  
**Status:** PUBLISHED  
**Version:** 1.0  
**Throttling:** Unlimited

### Endpoint

| Method | Path | Description |
|---|---|---|
| POST | `/oauth2/token` | Generate OAuth 2.0 access token |

**Base URL:** `https://sandbox.loop.co.ke/gateway/auth/1.0`  
**Full URL:** `https://sandbox.loop.co.ke/gateway/auth/1.0/oauth2/token`

### Authentication

HTTP Basic Auth. Username = Consumer Key, Password = Consumer Secret.  
Header: `Authorization: Basic <base64(consumerKey:consumerSecret)>`

### Request

**Content-Type:** `application/x-www-form-urlencoded`

| Parameter | Type | Required | Description |
|---|---|---|---|
| `grant_type` | string | YES | Must be `client_credentials` |

### Response (200 OK)

```json
{
  "access_token": "b8c8b8c8-b8c8-b8c8-b8c8-b8c8b8c8b8c8",
  "refresh_token": "d8d8d8d8-d8d8-d8d8-d8d8-d8d8d8d8d8d8",
  "token_type": "Bearer",
  "expires_in": 3600
}
```

| Field | Type | Description |
|---|---|---|
| `access_token` | string | Bearer token for API calls |
| `refresh_token` | string | May not be returned for client_credentials grant |
| `token_type` | string | Always `Bearer` |
| `expires_in` | integer | Validity in seconds from issuance |

### Errors

| HTTP | Error Code | Description |
|---|---|---|
| 400 | `invalid_request` | Missing or invalid parameters |
| 401 | `invalid_client` | Invalid consumer key or secret |
| 500 | `server_error` | Unexpected server error |

**Error Response Format:**
```json
{
  "error": "invalid_client",
  "error_description": "Client authentication failed"
}
```

**Error Codes (RFC 6749):** `invalid_request`, `invalid_client`, `invalid_grant`, `unauthorized_client`, `unsupported_grant_type`, `invalid_scope`, `invalid_token`, `insufficient_scope`, `server_error`

### Sandbox Behavior

Accepts any valid Consumer Key / Consumer Secret pair registered in the developer portal.

### Webhooks

Not applicable.

### Rate Limits

Throttling policy: Unlimited (documented).

### Notes

- Obtain Consumer Key and Consumer Secret from Developer Portal → Application → Sandbox Keys → Generate Keys
- Keep credentials confidential — never expose in client-side code, public repos, or logs
- `x-wso2-api-key-header: ApiKey` header is referenced in the spec — [LOOP INFORMATION REQUIRED: whether API key header is needed in addition to Bearer token]

---

## API 2: LOOP Prompt

**Category:** COLLECTIONS  
**API Name:** LOOP Prompt  
**Display Name:** LOOP Prompt  
**API ID (Portal):** a347d7e8-bf26-4bd6-9544-7ba1fc4c378e  
**Status:** PROTOTYPED (not yet PUBLISHED — may not be available for production use)  
**Version:** 2  
**Throttling:** Unlimited

**Description:** Sends a request-to-pay (RTP) prompt to a customer's LOOP mobile app, asking them to authorize a payment to a merchant till. Similar to STK Push but modelled as a merchant-initiated payment request with a stated reason.

### Endpoint

| Method | Path | Description |
|---|---|---|
| POST | `/services/process-request` | Process LOOP Prompt (Request-to-Pay) |

**Base URL:** `https://sandbox.loop.co.ke/gateway/loop-prompt/2`  
**Full URL:** `https://sandbox.loop.co.ke/gateway/loop-prompt/2/services/process-request`  
**operationId:** `processLoopPrompt`  
**serviceCode:** `NEO_MRCHNT_RTP`

### Authentication

Bearer token + HMAC-SHA256 signature

### Request Body

**Content-Type:** `application/json`

```json
{
  "serviceCode": "NEO_MRCHNT_RTP",
  "txnReference": "<uuid-v4>",
  "requestParameters": {
    "merchantTill": "<your_till>",
    "mobileNo": "2547XXXXXXXX",
    "amount": "100.00",
    "reason": "Payment for Order #123",
    "callBackUrl": "https://your-domain.com/webhooks/loop",
    "timestamp": "2026-08-14T10:00:00Z",
    "nonce": "<uuid-v4-lowercase>",
    "signature": "<hmac-sha256-hex>"
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `serviceCode` | string | YES | Must be `NEO_MRCHNT_RTP` |
| `txnReference` | string | YES | Unique reference per request (UUID v4 recommended) |
| `requestParameters.merchantTill` | string | YES | Merchant till collecting payment. Also input to signature. |
| `requestParameters.mobileNo` | string | YES | Customer mobile (2547XXXXXXXX or 07XXXXXXXX formats) |
| `requestParameters.amount` | string | YES | Amount as decimal string (e.g. `100.00`). Must be > 0. |
| `requestParameters.reason` | string | YES | Human-readable narration shown to customer on prompt |
| `requestParameters.callBackUrl` | string | YES | HTTPS URL for completion notification |
| `requestParameters.timestamp` | string | YES | ISO-8601 UTC `yyyy-MM-ddTHH:mm:ssZ` |
| `requestParameters.nonce` | string | YES | UUID v4 lowercase, fresh per request |
| `requestParameters.signature` | string | YES | HMAC-SHA256 of `merchantTill\|timestamp\|nonce` (lowercase hex) |

**Canonical signing string:** `merchantTill|timestamp|nonce`

### Response (HTTP 200)

Branch on body `statusCode`, not HTTP status.

| statusCode | Meaning |
|---|---|
| 200 | Prompt accepted and delivered |
| 400 | Bad request (expired timestamp, reused nonce, invalid params) |
| 401 | Unauthorized (bad signature, invalid till, expired token) |
| 503 | Prompt could not be delivered to customer device |

**Success data fields:**

| Field | Type | Description |
|---|---|---|
| `serviceTransactionStatus` | string | COMPLETED, PENDING, or FAILED |
| `requestReference` | string | LOOP's reference for this request |
| `txnReference` | string | Echo of your txnReference |
| `response.transactionRef` | string | LOOP transaction reference (use for correlation with callback) |
| `response.rspMessage` | string | SUCCESS on acceptance |
| `response.orderNo` | string | Order number |
| `response.orderToken` | string | Composite token |
| `response.orderDate` | string | yyyyMMdd |
| `response.totalAmount` | string | Total amount |
| `response.rspCode` | string | 00000000 on success |
| `response.loopRefNo` | string | LOOP internal reference |
| `response.serverTime` | string | yyyyMMddHHmmss |
| `response.responseId` | string | Unique response identifier |

### Callback Payload (CompletionCallbackPayload)

Sent to `callBackUrl` once customer responds:

| Field | Type | Description |
|---|---|---|
| `status` | string | COMPLETED for settled payment |
| `rspCode` | string | 00000000 on success |
| `transactionRef` | string | Correlation reference from synchronous response |
| `amount` | string | Amount paid |
| `currency` | string | ISO currency code |
| `resultTime` | string | yyyyMMddHHmmss |
| `merchantTill` | string | Till that collected payment |
| `mobileNo` | string | Customer mobile (254 format) |
| `reason` | string | Narration from request |
| `loopRefNo` | string | LOOP reference |

**Note from documentation:** "the exact callback field set is still to be confirmed by the LOOP integrations team, so treat any fields beyond `statusCode` and `txnReference` as provisional until confirmed for your integration."

### Errors

Same error envelope as other LOOP APIs.

### Sandbox Behavior

PROTOTYPED status — may not be fully available in sandbox.  
[LOOP INFORMATION REQUIRED: sandbox test tills and credentials for LOOP Prompt]

### Webhooks

**YES** — async completion callback via `callBackUrl`. Acknowledge with HTTP 2xx quickly. Stay idempotent on `txnReference`.

### Notes

- Call is synchronous (confirms request accepted), but payment outcome is confirmed asynchronously via callback
- Never release goods on the synchronous response — only on the callback
- API status is PROTOTYPED, meaning it may not be fully production-ready

---

## API 3: Merchant Transaction Inquiry

**Category:** TRANSACTIONS  
**API Name:** Merchant Transaction Inquiry  
**Display Name:** Transaction Status Inquiry  
**API ID (Portal):** e2ad613e-a4b0-4013-b404-451266f611b0  
**Status:** PUBLISHED  
**Version:** 1.0.0  
**Throttling:** Unlimited

**Description:** Look up the current status of a merchant transaction by its original transaction reference. Fully synchronous and read-only.

### Endpoint

| Method | Path | Description |
|---|---|---|
| POST | `/services/process-request` | Merchant transaction status inquiry |

**Base URL:** `https://sandbox.loop.co.ke/gateway/transaction-inquiry/1.0.0`  
**Full URL:** `https://sandbox.loop.co.ke/gateway/transaction-inquiry/1.0.0/services/process-request`  
**operationId:** `inquireMerchantTransaction`  
**serviceCode:** `MRCHNT_TXN_INQUIRY`

### Authentication

Bearer token + HMAC-SHA256 signature

### Request Body

**Important:** There are TWO `txnReference` fields — one at envelope level (identifies this inquiry call, must be unique per call including repeat polls), and one inside `requestParameters` (identifies the ORIGINAL transaction being inquired about, stays the same across polls).

```json
{
  "serviceCode": "MRCHNT_TXN_INQUIRY",
  "txnReference": "<new-uuid-for-this-inquiry-call>",
  "requestParameters": {
    "merchantTill": "133239",
    "txnReference": "<original-transaction-txnReference>",
    "timestamp": "2026-08-14T10:00:00Z",
    "nonce": "<uuid-v4-lowercase>",
    "signature": "<hmac-sha256-hex>"
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `serviceCode` | string | YES | Must be `MRCHNT_TXN_INQUIRY` |
| `txnReference` | string | YES | Unique reference for THIS inquiry call (not the original txn) |
| `requestParameters.merchantTill` | string | YES | Till the original transaction belongs to |
| `requestParameters.txnReference` | string | YES | Reference of the ORIGINAL transaction being inquired |
| `requestParameters.timestamp` | string | YES | ISO-8601 UTC `yyyy-MM-ddTHH:mm:ssZ` |
| `requestParameters.nonce` | string | YES | UUID v4 lowercase, fresh per call including polls |
| `requestParameters.signature` | string | YES | HMAC-SHA256 of `merchantTill\|timestamp\|nonce` |

**Canonical signing string:** `merchantTill|timestamp|nonce`

### Response (HTTP 200)

| statusCode | Meaning |
|---|---|
| 200 | Lookup executed, transaction details in data |
| 401 | Unauthorized |
| 404 | Duplicate envelope txnReference |

**Success data fields:**

| Field | Type | Description |
|---|---|---|
| `serviceTransactionStatus` | string | COMPLETED once lookup executed |
| `requestReference` | string | LOOP's internal reference for this inquiry |
| `txnReference` | string | Echo of envelope reference |
| `response.status` | string | COMPLETED, FAILED, or PENDING |
| `response.finalState` | boolean | true = terminal state, stop polling; false = still in flight |
| `response.amount` | string | Transaction amount |
| `response.currency` | string | ISO 4217 (e.g. KES) |
| `response.tillNo` | string | Merchant till |
| `response.resultCode` | string | 00000000 = success |
| `response.resultDesc` | string | Human-readable result |
| `response.initiatedAt` | string | yyyy-MM-dd HH:mm:ss |
| `response.lastUpdatedAt` | string | yyyy-MM-dd HH:mm:ss |
| `response.transaction` | object | Nested original transaction snapshot |

**Transaction statuses:** COMPLETED, FAILED, PENDING

### Retry Behavior

Safe to retry (read-only). On statusCode 404 (duplicate reference) or HTTP 504, retry with a **fresh** envelope `txnReference` and fresh security parameters. On statusCode 401, re-sign before retrying.

### Sandbox Test Credentials

| Merchant Till | Secret Key |
|---|---|
| 133238 | `hyqd7bwMr9Kv-C5PW4n7uF4TiMnMp_hyvyhYYkYlcU8` |
| 133239 | `hyqd7bwMr9Kv-C5PW4n7uF4TiMnMp_hyvyhYYkYlcU8` |
| 133240 | `hyqd7bwMr9Kv-C5PW4n7uF4TiMnMp_hyvyhYYkYlcU8` |

### Webhooks

None — fully synchronous.

### Notes

- Companion to Transaction History — use Inquiry to follow one specific transaction to its terminal state
- Poll with backoff when `finalState: false`; stop when `finalState: true`
- Each poll needs a fresh envelope `txnReference`, `timestamp`, `nonce`, and `signature`

---

## API 4: Merchant Transaction History

**Category:** TRANSACTIONS  
**API Name:** MerchantTransactionHistory  
**Display Name:** Transaction History  
**API ID (Portal):** c2f8d497-33ef-4e4c-96a4-b60c3279ab71  
**Status:** PUBLISHED  
**Version:** 1.0.0  
**Throttling:** Unlimited

**Description:** Retrieves the most recent transactions on a merchant till (payments, payouts, other activity), each with status, amount, timestamps and references. Fully synchronous and read-only.

### Endpoint

| Method | Path | Description |
|---|---|---|
| POST | `/services/process-request` | Merchant transaction history retrieval |

**Base URL:** `https://sandbox.loop.co.ke/gateway/transaction-history/1.0.0`  
**Full URL:** `https://sandbox.loop.co.ke/gateway/transaction-history/1.0.0/services/process-request`  
**operationId:** `retrieveMerchantTransactionHistory`  
**serviceCode:** `MRCHNT_TXN_HISTORY`

### Authentication

Bearer token + HMAC-SHA256 signature

### Request Body

```json
{
  "serviceCode": "MRCHNT_TXN_HISTORY",
  "txnReference": "<uuid-v4-unique-per-call>",
  "requestParameters": {
    "merchantTill": "133239",
    "limit": 10,
    "timestamp": "2026-08-14T10:00:00Z",
    "nonce": "<uuid-v4-lowercase>",
    "signature": "<hmac-sha256-hex>"
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `serviceCode` | string | YES | Must be `MRCHNT_TXN_HISTORY` |
| `txnReference` | string | YES | Unique reference per call (UUID v4) — identifies this history call, not a transaction |
| `requestParameters.merchantTill` | string | YES | Till whose history is requested |
| `requestParameters.limit` | integer | YES | Max transactions to return (most recent first). **Not part of signing string.** |
| `requestParameters.timestamp` | string | YES | ISO-8601 UTC `yyyy-MM-ddTHH:mm:ssZ` |
| `requestParameters.nonce` | string | YES | UUID v4 lowercase, fresh per call |
| `requestParameters.signature` | string | YES | HMAC-SHA256 of `merchantTill\|timestamp\|nonce` (limit excluded from signing) |

**Canonical signing string:** `merchantTill|timestamp|nonce`  
**Note:** `limit` is NOT included in the canonical signing string.

### Response (HTTP 200)

| statusCode | Meaning |
|---|---|
| 200 | Success — transaction list in data |
| 401 | Unauthorized |
| 404 | Duplicate envelope txnReference |

**Success data:**

| Field | Type | Description |
|---|---|---|
| `response.count` | integer | Number of transactions returned (≤ limit) |
| `response.limit` | integer | Echo of requested limit |
| `response.tillNo` | string | Till the history belongs to |
| `response.transactions[]` | array | List of transactions, most recent first |
| `transactions[].txnReference` | string | Transaction reference |
| `transactions[].status` | string | COMPLETED, FAILED, PENDING |
| `transactions[].finalState` | boolean | true = terminal state |
| `transactions[].amount` | string | Transaction amount |
| `transactions[].currency` | string | KES |
| `transactions[].tillNo` | string | Till number |
| `transactions[].msisdn` | string | Customer mobile number |
| `transactions[].initiatedAt` | string | yyyy-MM-dd HH:mm:ss |
| `transactions[].lastUpdatedAt` | string | yyyy-MM-dd HH:mm:ss |
| `transactions[].retryCount` | integer | Retry count |
| `transactions[].resultCode` | string | 00000000 = success |
| `transactions[].resultDesc` | string | Human-readable result |

### Retry Behavior

Safe to retry (read-only). Retry with fresh envelope `txnReference` and fresh security parameters.

### Sandbox Test Credentials

Same as Transaction Inquiry (tills 133238/133239/133240, shared secret).

### Webhooks

None — fully synchronous.

### Notes

- Use this API to sweep recent activity on a schedule; use Transaction Inquiry for individual in-flight transactions
- Transactions are returned most recent first
- `count` can be lower than `limit` if till has fewer transactions

---

## API 5: Mpesa Prompt (M-Pesa STK Push)

**Category:** COLLECTIONS  
**API Name:** Mpesa Prompt  
**Display Name:** LOOP M-Pesa Prompt  
**API ID (Portal):** 0d01bb5c-9a03-4887-8fa1-e5f3d926741d  
**Status:** PUBLISHED  
**Version:** 2.0  
**Throttling:** Unlimited

**Description:** Send a payment request to a customer's M-Pesa phone. Customer receives a prompt, reviews amount, and taps to approve. Payment collected into merchant LOOP BIZ till. Asynchronous completion via callback.

### Endpoint

| Method | Path | Description |
|---|---|---|
| POST | `/services/process-request` | Initiate M-Pesa STK Push |

**Base URL:** `https://sandbox.loop.co.ke/gateway/mpesa-prompt/2.0`  
**Full URL:** `https://sandbox.loop.co.ke/gateway/mpesa-prompt/2.0/services/process-request`  
**operationId:** `processNeoMerchantStkPush`  
**serviceCode:** `NEO_MRCHNT_STK`

### Authentication

Bearer token + HMAC-SHA256 signature

### Request Body

```json
{
  "serviceCode": "NEO_MRCHNT_STK",
  "txnReference": "<uuid-v4>",
  "requestParameters": {
    "tillNo": "127041",
    "payMblNo": "0704540384",
    "amount": "2",
    "extRefNo": "12312312",
    "callBackUrl": "https://your-domain.com/webhooks/loop",
    "timestamp": "2026-08-14T10:00:00Z",
    "nonce": "<uuid-v4-lowercase>",
    "signature": "<hmac-sha256-hex>"
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `serviceCode` | string | YES | Must be `NEO_MRCHNT_STK` |
| `txnReference` | string | YES | Unique reference per request (UUID v4). Duplicate rejected with statusCode 404. |
| `requestParameters.tillNo` | string | YES | Merchant till. Also input to signature. |
| `requestParameters.payMblNo` | string | YES | Customer mobile number to send prompt to |
| `requestParameters.amount` | string | YES | Amount in KES |
| `requestParameters.extRefNo` | string | YES | External reference for your records and reconciliation |
| `requestParameters.callBackUrl` | string | YES | HTTPS URL for final payment outcome |
| `requestParameters.timestamp` | string | YES | ISO-8601 UTC `yyyy-MM-ddTHH:mm:ssZ` |
| `requestParameters.nonce` | string | YES | UUID v4 lowercase, fresh per request |
| `requestParameters.signature` | string | YES | HMAC-SHA256 of `tillNo\|timestamp\|nonce` (lowercase hex) |

**Canonical signing string:** `tillNo|timestamp|nonce`  
**Note:** For this API, the signing string uses `tillNo` (not `merchantTill`).

### Response (HTTP 200)

Branch on body `statusCode`.

| statusCode | Meaning | Resolution |
|---|---|---|
| 200 | Request accepted | Check `data.serviceTransactionStatus` |
| 400 | Timestamp expired or in future | Generate fresh UTC timestamp |
| 400 | Nonce already used | Generate new unique nonce |
| 400 | Signing fields at request root instead of requestParameters | Move timestamp/nonce/signature into requestParameters |
| 400 | Missing/invalid field | Review required params |
| 401 | Bearer token invalid/expired | Generate fresh token |
| 401 | Signature verification failed | Check signing string order, correct secret, hex encoding |
| 503 | Prompt could not be delivered | Retry after delay, verify mobile number |

**Success data:**

| Field | Type | Description |
|---|---|---|
| `serviceTransactionStatus` | string | COMPLETED, PENDING, or FAILED |
| `requestReference` | string | LOOP reference |
| `txnReference` | string | Echo of request txnReference |
| `response.transactionRef` | string | LOOP transaction reference |
| `response.responseDetails.totalAmount` | string | Amount |
| `response.responseDetails.refNo` | string | Reference number |
| `response.responseDetails.rspCode` | string | 00000000 = success |
| `response.responseDetails.orderNo` | string | Order number |
| `response.responseDetails.orderToken` | string | Order token |
| `response.responseDetails.loopRefNo` | string | LOOP reference |
| `response.responseDetails.serverTime` | string | yyyyMMddHHmmss |
| `response.responseDetails.responseId` | string | Response identifier |

### Callback Payload

LOOP POSTs final outcome to `callBackUrl`:

[LOOP INFORMATION REQUIRED: exact callback field set for Mpesa Prompt — documentation notes it "is still to be confirmed by the LOOP integrations team". The LOOP Prompt spec has a `CompletionCallbackPayload` schema that may apply.]

### Retry Behavior

On statusCode 503: retry after short delay, verify customer mobile number.  
On 400/401: correct payload or credentials before retrying — same payload will fail the same way.  
**Do not reuse `txnReference` on retries** — it will be rejected as duplicate.

### Sandbox Behavior

Sandbox till number and signing secret issued on Developer Portal.  
[LOOP INFORMATION REQUIRED: specific sandbox test tills for Mpesa Prompt]

### Webhooks

**YES** — async completion via `callBackUrl`. Acknowledge quickly with HTTP 2xx.  
Never release goods on synchronous response — only on callback.

---

## API 6: Pay to LOOP Till

**Category:** PAYMENTS  
**API Name:** Pay to LOOP till  
**Display Name:** Pay to LOOP till  
**API ID (Portal):** 69a09cd9-8d37-4f16-958f-e95afb8dd515  
**Status:** PUBLISHED  
**Version:** 1.0  
**Throttling:** Unlimited

**Description:** Pay from your LOOP till to another LOOP merchant till. Payment stays entirely within the LOOP network. Useful for inter-merchant payments, settling dues, or moving funds between your own tills. Fully synchronous.

### Endpoint

| Method | Path | Description |
|---|---|---|
| POST | `/services/process-request` | Pay to LOOP Till (Merchant-to-Merchant) |

**Base URL:** `https://sandbox.loop.co.ke/gateway/pay-to-looptill/1.0`  
**Full URL:** `https://sandbox.loop.co.ke/gateway/pay-to-looptill/1.0/services/process-request`  
**serviceCode:** `MRCHNT_PAYMENTS`

### Authentication

Bearer token + HMAC-SHA256 signature

### Request Body

```json
{
  "serviceCode": "MRCHNT_PAYMENTS",
  "txnReference": "<uuid-v4>",
  "requestParameters": {
    "merchantTill": "<your-till>",
    "merchantRcvTill": "<receiving-loop-till>",
    "accountNumber": "<reference>",
    "amount": "1000",
    "channel": "LOOP",
    "timestamp": "2026-08-14T10:00:00Z",
    "nonce": "<uuid-v4-lowercase>",
    "signature": "<hmac-sha256-hex>"
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `serviceCode` | string | YES | Must be `MRCHNT_PAYMENTS` |
| `txnReference` | string | YES | Unique reference per request |
| `requestParameters.merchantTill` | string | YES | Your till (funds sent from here). Input to signature. |
| `requestParameters.merchantRcvTill` | string | YES | Receiving LOOP merchant till number |
| `requestParameters.accountNumber` | string | YES | Reference associated with receiving till |
| `requestParameters.amount` | string | YES | Amount in KES |
| `requestParameters.channel` | string | YES | Must be `LOOP` |
| `requestParameters.timestamp` | string | YES | ISO-8601 UTC |
| `requestParameters.nonce` | string | YES | UUID v4 lowercase |
| `requestParameters.signature` | string | YES | HMAC-SHA256 of `merchantTill\|timestamp\|nonce` |

**Canonical signing string:** `merchantTill|timestamp|nonce`

### Response

| Field | Type | Description |
|---|---|---|
| `data.serviceTransactionStatus` | string | COMPLETED, PENDING, or FAILED |
| `data.requestReference` | string | LOOP reference |
| `data.response.rspCode` | string | `OGW00000` = success |
| `data.response.requestId` | string | Gateway request identifier |
| `data.response.service` | string | Downstream operation invoked |
| `data.response.responseId` | string | Unique response identifier |

### Webhooks

None — fully synchronous. Check response directly for outcome.

---

## API 7: Pay to M-Pesa Till (Buy Goods)

**Category:** PAYMENTS  
**API Name:** Pay to M-Pesa Till  
**Display Name:** Pay to M-Pesa Till  
**API ID (Portal):** 6f099d9a-d42a-47d9-a8e1-b24630957a90  
**Status:** PUBLISHED  
**Version:** 1.0  
**Throttling:** Unlimited

**Description:** Pay directly from your LOOP BIZ account to an M-Pesa buy goods till. Equivalent to scanning a till for a buy-goods payment, initiated programmatically. Fully synchronous — no callback.

### Endpoint

| Method | Path | Description |
|---|---|---|
| POST | `/services/process-request` | Pay to M-Pesa Till (Buy Goods) |

**Base URL:** `https://sandbox.loop.co.ke/gateway/pay-to-mpesa-till/1.0`  
**Full URL:** `https://sandbox.loop.co.ke/gateway/pay-to-mpesa-till/1.0/services/process-request`  
**serviceCode:** `MRCHNT_PAYMENTS`

### Request Body

```json
{
  "serviceCode": "MRCHNT_PAYMENTS",
  "txnReference": "<uuid-v4>",
  "requestParameters": {
    "merchantTill": "<your-till>",
    "merchantRcvTill": "<mpesa-buy-goods-till>",
    "accountNumber": "<reference>",
    "amount": "500",
    "channel": "LOOP",
    "timestamp": "2026-08-14T10:00:00Z",
    "nonce": "<uuid-v4-lowercase>",
    "signature": "<hmac-sha256-hex>"
  }
}
```

**Canonical signing string:** `merchantTill|timestamp|nonce`  
**channel:** `LOOP`

### Webhooks

None — fully synchronous.

---

## API 8: Pay to M-Pesa Paybill

**Category:** PAYMENTS  
**API Name:** Pay To Paybill  
**Display Name:** Pay To M-Pesa Paybill  
**API ID (Portal):** 1083f898-22c4-497e-bd49-5fcb0ca5a887  
**Status:** PUBLISHED  
**Version:** 1.0  
**Throttling:** Unlimited

**Description:** Pay a bill directly from your LOOP till to any M-Pesa paybill. Useful for settling utility bills, vendor invoices, or any obligation accepting M-Pesa paybill. Fully synchronous.

### Endpoint

| Method | Path | Description |
|---|---|---|
| POST | `/services/process-request` | Pay to M-Pesa Paybill |

**Base URL:** `https://sandbox.loop.co.ke/gateway/pay-to-paybill/1.0`  
**Full URL:** `https://sandbox.loop.co.ke/gateway/pay-to-paybill/1.0/services/process-request`  
**serviceCode:** `MRCHNT_PAYMENTS`

### Request Body

```json
{
  "serviceCode": "MRCHNT_PAYMENTS",
  "txnReference": "<uuid-v4>",
  "requestParameters": {
    "merchantTill": "<your-till>",
    "merchantRcvTill": "<mpesa-paybill-business-number>",
    "accountNumber": "<customer-account-number>",
    "amount": "2500",
    "channel": "LOOP",
    "timestamp": "2026-08-14T10:00:00Z",
    "nonce": "<uuid-v4-lowercase>",
    "signature": "<hmac-sha256-hex>"
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `requestParameters.merchantRcvTill` | string | YES | M-Pesa paybill business number |
| `requestParameters.accountNumber` | string | YES | Account reference the paybill expects (e.g. customer account number) |
| `requestParameters.channel` | string | YES | `LOOP` |

**Canonical signing string:** `merchantTill|timestamp|nonce`

**Success response code:** `OGW00000`

### Webhooks

None — fully synchronous.

---

## API 9: Send Money — LOOP

**Category:** PAYMENTS  
**API Name:** Send Money - Loop  
**Display Name:** Send Money - Loop  
**API ID (Portal):** 2f513622-1c1e-4c0d-a2d9-a9a5c372378e  
**Status:** PUBLISHED  
**Version:** 1.0  
**Throttling:** Unlimited

**Description:** Send funds directly from a merchant's LOOP BIZ account to a recipient's LOOP mobile wallet. Fully synchronous.

### Endpoint

| Method | Path | Description |
|---|---|---|
| POST | `/services/process-service-request2` | Send Money — LOOP |

**Base URL:** `https://sandbox.loop.co.ke/gateway/send-money-loop/1.0`  
**Full URL:** `https://sandbox.loop.co.ke/gateway/send-money-loop/1.0/services/process-service-request2`  
**Note:** This API uses path `/services/process-service-request2` (not `/services/process-request`).  
**serviceCode:** `MRCHNT_SENDMONEY`

### Authentication

Bearer token + HMAC-SHA256 signature

### Request Body

```json
{
  "serviceCode": "MRCHNT_SENDMONEY",
  "txnReference": "<uuid-v4>",
  "requestParameters": {
    "channel": "LOOP",
    "merchantTill": "<your-till>",
    "recipientMobileNo": "254704540384",
    "amount": "500.00",
    "purposeOfPayment": "Supplier payment",
    "timestamp": "2026-08-14T10:00:00Z",
    "nonce": "<uuid-v4-lowercase>",
    "signature": "<hmac-sha256-hex>"
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `serviceCode` | string | YES | Must be `MRCHNT_SENDMONEY` |
| `txnReference` | string | YES | Unique reference per request |
| `requestParameters.channel` | string | YES | `LOOP` |
| `requestParameters.merchantTill` | string | YES | Till funds are drawn from. Input to signature. |
| `requestParameters.recipientMobileNo` | string | YES | Recipient mobile (2547XXXXXXXX format) identifying LOOP wallet |
| `requestParameters.amount` | string | YES | Amount as decimal string. Must be > 0. |
| `requestParameters.purposeOfPayment` | string | YES | Reason for payout |
| `requestParameters.timestamp` | string | YES | ISO-8601 UTC |
| `requestParameters.nonce` | string | YES | UUID v4 lowercase |
| `requestParameters.signature` | string | YES | HMAC-SHA256 of `merchantTill\|timestamp\|nonce` |

**Canonical signing string:** `merchantTill|timestamp|nonce`

### Response

| Field | Type | Description |
|---|---|---|
| `data.serviceTransactionStatus` | string | COMPLETED once executed |
| `data.response.transferStatus` | string | `S` = successful |
| `data.response.transferOrderId` | string | Primary reconciliation key |
| `data.response.transferRefNo` | string | Transfer reference number |
| `data.response.rspCode` | string | Processing response code |

### Webhooks

None — fully synchronous. By the time HTTP 200 is received, the transfer has been executed.

---

## API 10: Send Money — M-Pesa

**Category:** PAYMENTS  
**API Name:** Send Money - M-Pesa  
**Display Name:** Send Money - M-Pesa  
**API ID (Portal):** 94bf6ace-5b88-4374-9898-3e45795aa9b1  
**Status:** PUBLISHED  
**Version:** 1.0  
**Throttling:** Unlimited

**Description:** Pay money out of LOOP BIZ account into a recipient's M-Pesa account. Fully synchronous — no callback. Same underlying endpoint as LOOP and PesaLink; only `channel` differs.

### Endpoint

| Method | Path | Description |
|---|---|---|
| POST | `/services/process-request` | Send Money — M-Pesa |

**Base URL:** `https://sandbox.loop.co.ke/gateway/send-money-mpesa/1.0`  
**Full URL:** `https://sandbox.loop.co.ke/gateway/send-money-mpesa/1.0/services/process-request`  
**serviceCode:** `MRCHNT_SENDMONEY`

### Request Body

```json
{
  "serviceCode": "MRCHNT_SENDMONEY",
  "txnReference": "<uuid-v4>",
  "requestParameters": {
    "channel": "MPESA",
    "merchantTill": "<your-till>",
    "recipientMobileNo": "254704540384",
    "amount": "500.00",
    "purposeOfPayment": "Refund",
    "timestamp": "2026-08-14T10:00:00Z",
    "nonce": "<uuid-v4-lowercase>",
    "signature": "<hmac-sha256-hex>"
  }
}
```

| Field | Value | Notes |
|---|---|---|
| `channel` | `MPESA` | Required for M-Pesa payout |
| `recipientMobileNo` | 254XXXXXXXXX | M-Pesa account identifier |

**Canonical signing string:** `merchantTill|timestamp|nonce`

### Webhooks

None — fully synchronous.

---

## API 11: Send Money — PesaLink

**Category:** PAYMENTS  
**API Name:** Send Money Pesalink  
**Display Name:** Send Money - Pesalink  
**API ID (Portal):** f63e5f24-453f-4f6d-a692-2edfcfb1d886  
**Status:** PUBLISHED  
**Version:** 1.0  
**Throttling:** Unlimited

**Description:** Send money from LOOP BIZ account directly to a recipient's bank account via PesaLink, using their registered mobile number. Fully synchronous.

### Endpoint

| Method | Path | Description |
|---|---|---|
| POST | `/services/process-request` | Send Money via PesaLink |

**Base URL:** `https://sandbox.loop.co.ke/gateway/send-money-pesalink/1.0`  
**Full URL:** `https://sandbox.loop.co.ke/gateway/send-money-pesalink/1.0/services/process-request`  
**serviceCode:** `MRCHNT_SENDMONEY`

### Request Body

```json
{
  "serviceCode": "MRCHNT_SENDMONEY",
  "txnReference": "<uuid-v4>",
  "requestParameters": {
    "merchantTill": "<your-till>",
    "recipientMobileNo": "254704540384",
    "amount": "10000",
    "purposeOfPayment": "Supplier invoice",
    "channel": "PESALINK",
    "timestamp": "2026-08-14T10:00:00Z",
    "nonce": "<uuid-v4-lowercase>",
    "signature": "<hmac-sha256-hex>"
  }
}
```

| Field | Value | Notes |
|---|---|---|
| `channel` | `PESALINK` | Routes through PesaLink network to bank account |
| `recipientMobileNo` | 254XXXXXXXXX (no leading +) | Mobile number linked to bank account |

**Canonical signing string:** `merchantTill|timestamp|nonce`

### Webhooks

None — fully synchronous.

---

## API Capability Classification

| API | Category | Status | Sync/Async | Webhook | MCP Tool |
|---|---|---|---|---|---|
| Authorisation | AUTH | PUBLISHED | Sync | No | Internal |
| LOOP Prompt | COLLECTIONS | PROTOTYPED | Async | YES | `initiate_loop_prompt` |
| Transaction Inquiry | TRANSACTIONS | PUBLISHED | Sync | No | `get_transaction_status` |
| Transaction History | TRANSACTIONS | PUBLISHED | Sync | No | `list_transactions` |
| Mpesa Prompt | COLLECTIONS | PUBLISHED | Async | YES | `initiate_mpesa_stk_push` |
| Pay to LOOP Till | PAYMENTS | PUBLISHED | Sync | No | `pay_to_loop_till` |
| Pay to M-Pesa Till | PAYMENTS | PUBLISHED | Sync | No | `pay_to_mpesa_till` |
| Pay to Paybill | PAYMENTS | PUBLISHED | Sync | No | `pay_to_paybill` |
| Send Money LOOP | PAYMENTS | PUBLISHED | Sync | No | `send_money_loop` |
| Send Money M-Pesa | PAYMENTS | PUBLISHED | Sync | No | `send_money_mpesa` |
| Send Money PesaLink | PAYMENTS | PUBLISHED | Sync | No | `send_money_pesalink` |

---

## Common Error Patterns

| Condition | statusCode | Resolution |
|---|---|---|
| Expired/future timestamp | 400 | Generate fresh UTC timestamp |
| Reused nonce | 400 | Generate new unique UUID v4 |
| Signing fields at wrong level | 400 | Move timestamp/nonce/signature inside requestParameters |
| Missing required field | 400 | Review all required params |
| Invalid/expired Bearer token | 401 | Generate fresh token |
| Signature verification failed | 401 | Check signing string order, correct secret, lowercase hex |
| Wrong merchant till | 401 | Verify till belongs to your account |
| Duplicate txnReference | 404 | Use fresh unique txnReference |
| Prompt not delivered | 503 | Retry after delay, verify mobile number |
| Gateway timeout | HTTP 504 | Retry with fresh envelope (safe for read-only; avoid for writes) |

---

## Not Documented / Requires LOOP Information

The following capabilities are **not documented** in the API specs and should be marked `[LOOP INFORMATION REQUIRED]`:

- Merchant account management / onboarding APIs
- Till provisioning APIs
- Balance inquiry (no balance API documented)
- Refund / reversal APIs (not documented)
- Settlement APIs (not documented)
- Reconciliation APIs (not documented)
- Merchant profile APIs (not documented)
- Rate limits beyond "Unlimited" throttling policy
- Production base URL (sandbox URL confirmed as `https://sandbox.loop.co.ke`)
- Whether `x-wso2-api-key-header: ApiKey` is required in addition to Bearer token
- Exact webhook signature verification mechanism for incoming callbacks
- Webhook retry policies
- Transaction amount limits (minimum/maximum)
- Supported currency list beyond KES examples
- Token revocation endpoint
- LOOP Prompt sandbox test credentials (only tills 133238-133240 with shared secret documented for Transaction History/Inquiry)
- Mpesa Prompt sandbox-specific till and secret (referenced as "issued to you on the Developer Portal")
