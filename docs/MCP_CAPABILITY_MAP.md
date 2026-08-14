# MCP Capability Map

**Source:** LOOP API Inventory (docs/LOOP_API_INVENTORY.md)  
**Date:** 2026-08-14  
**MCP SDK:** Official MCP Python SDK (mcp)

This document maps every documented LOOP API capability to an MCP tool, resource, or prompt.

---

## Design Principles

1. **Semantic tools over raw REST** — Tools are named for what the developer wants to accomplish, not the HTTP method + path.
2. **Risk-classified** — Every tool has a risk level: READ, WRITE, or SENSITIVE.
3. **Policy-gated** — WRITE and SENSITIVE tools pass through the policy engine before execution.
4. **Approval-required** — SENSITIVE operations require explicit human confirmation.
5. **No raw credentials in tool descriptions** — Secrets never appear in MCP tool metadata.

---

## Risk Classification

| Level | Description | Examples |
|---|---|---|
| READ | Safe, read-only, no financial state change | `get_transaction_status`, `list_transactions` |
| WRITE | Creates or modifies financial state | `initiate_mpesa_stk_push`, `pay_to_loop_till` |
| SENSITIVE | Direct money movement, irreversible | `send_money_loop`, `send_money_mpesa`, `send_money_pesalink` |

---

## MCP Tool Catalog

### AUTH Group (Internal — Not exposed as MCP tools)

Authentication is handled internally by the LOOP Adapter and Auth service.  
Tokens are obtained and refreshed automatically.  
Credentials are **never** passed through MCP tool calls.

| LOOP API | MCP Exposure | Reason |
|---|---|---|
| Authorisation (`/oauth2/token`) | Internal only | Credentials must never pass through agent/tool layer |

---

### COLLECTIONS Group

#### Tool: `initiate_mpesa_stk_push`

**LOOP API:** Mpesa Prompt (LOOP M-Pesa Prompt)  
**Status:** PUBLISHED  
**Risk:** WRITE  
**Approval:** Policy check required; sandbox auto-approved in demo  
**Async:** YES — outcome via webhook callback

**Description:**  
Send an M-Pesa STK Push payment request to a customer's mobile phone. The customer receives a prompt on their device, reviews the amount, and taps to approve. The payment is collected into the merchant LOOP BIZ till once approved.

**MCP Tool Definition:**
```python
name: "initiate_mpesa_stk_push"
description: """
Initiate an M-Pesa STK Push (Mpesa Prompt) to collect payment from a customer.
Sends a payment prompt to the customer's M-Pesa mobile number.
The customer must approve the prompt on their device.
Payment outcome is confirmed asynchronously via webhook.
WRITE operation — requires policy approval.
"""
```

**Input Schema:**
```json
{
  "customer_phone": "string (required) - Customer M-Pesa mobile number (07XXXXXXXX or 2547XXXXXXXX)",
  "amount": "string (required) - Amount in KES (e.g. '500')",
  "external_reference": "string (required) - Your unique reference for this transaction",
  "callback_url": "string (optional) - Override default webhook URL"
}
```

**Output Schema:**
```json
{
  "success": "boolean",
  "transaction_reference": "string - LOOP transaction reference for tracking",
  "request_reference": "string - LOOP request reference",
  "status": "string - COMPLETED | PENDING | FAILED",
  "message": "string",
  "order_no": "string",
  "loop_ref_no": "string"
}
```

**Policy Checks:**
- Authentication valid
- Amount > 0
- Merchant till configured
- Environment = sandbox (for demo)
- Reference uniqueness

---

#### Tool: `initiate_loop_prompt`

**LOOP API:** LOOP Prompt  
**Status:** PROTOTYPED (may not be fully available)  
**Risk:** WRITE  
**Approval:** Policy check required  
**Async:** YES — outcome via webhook callback

**Description:**  
Send a LOOP Request-to-Pay (RTP) prompt to a customer's LOOP mobile app. Similar to STK Push but modelled as a merchant-initiated payment request with a stated reason. Customer receives a push notification in the LOOP mobile app.

**Input Schema:**
```json
{
  "customer_phone": "string (required) - Customer LOOP mobile number",
  "amount": "string (required) - Amount in KES",
  "reason": "string (required) - Reason shown to customer on prompt",
  "callback_url": "string (optional) - Override default webhook URL"
}
```

**Output Schema:**
```json
{
  "success": "boolean",
  "transaction_reference": "string",
  "request_reference": "string",
  "status": "string",
  "order_no": "string",
  "loop_ref_no": "string",
  "note": "string - API is PROTOTYPED status"
}
```

**Note:** LOOP Prompt is PROTOTYPED — may have limited sandbox availability.

---

### TRANSACTIONS Group

#### Tool: `get_transaction_status`

**LOOP API:** Merchant Transaction Inquiry  
**Status:** PUBLISHED  
**Risk:** READ  
**Approval:** Automatic  
**Async:** NO — synchronous

**Description:**  
Look up the current status of a specific transaction by its reference. Returns whether the transaction is COMPLETED, FAILED, or still PENDING (in-flight). Use `finalState: true` to know polling can stop.

**MCP Tool Definition:**
```python
name: "get_transaction_status"
description: """
Look up the current status of a LOOP transaction.
Returns COMPLETED, FAILED, or PENDING status.
When finalState is true, the status is terminal — stop polling.
READ operation — no policy gate.
"""
```

**Input Schema:**
```json
{
  "transaction_reference": "string (required) - The txnReference of the original transaction to look up",
  "merchant_till": "string (optional) - Till that processed the transaction (uses default if not set)"
}
```

**Output Schema:**
```json
{
  "transaction_reference": "string",
  "status": "string - COMPLETED | FAILED | PENDING",
  "final_state": "boolean - true means status is terminal",
  "amount": "string",
  "currency": "string",
  "result_code": "string",
  "result_description": "string",
  "initiated_at": "string",
  "last_updated_at": "string",
  "till_no": "string",
  "customer_mobile": "string"
}
```

**Policy Checks:**
- Authentication valid
- Merchant till belongs to authenticated account

---

#### Tool: `list_transactions`

**LOOP API:** Merchant Transaction History  
**Status:** PUBLISHED  
**Risk:** READ  
**Approval:** Automatic  
**Async:** NO — synchronous

**Description:**  
Retrieve the most recent transactions for a merchant till. Returns transactions most-recent-first with their status, amount, and references. Use this to sweep recent activity; use `get_transaction_status` for individual in-flight transactions.

**MCP Tool Definition:**
```python
name: "list_transactions"
description: """
Retrieve recent transaction history for a merchant till.
Returns transactions most-recent-first.
For in-flight transactions (finalState: false), follow up with get_transaction_status.
READ operation — no policy gate.
"""
```

**Input Schema:**
```json
{
  "limit": "integer (optional, default 10) - Maximum number of transactions to return",
  "merchant_till": "string (optional) - Till to query (uses default if not set)"
}
```

**Output Schema:**
```json
{
  "till_no": "string",
  "count": "integer",
  "limit": "integer",
  "transactions": [
    {
      "transaction_reference": "string",
      "status": "string - COMPLETED | FAILED | PENDING",
      "final_state": "boolean",
      "amount": "string",
      "currency": "string",
      "customer_mobile": "string",
      "initiated_at": "string",
      "last_updated_at": "string",
      "result_code": "string",
      "result_description": "string"
    }
  ]
}
```

---

### PAYMENTS Group

#### Tool: `pay_to_loop_till`

**LOOP API:** Pay to LOOP till  
**Status:** PUBLISHED  
**Risk:** WRITE  
**Approval:** Policy check required  
**Async:** NO — synchronous

**Description:**  
Pay from your LOOP till to another LOOP merchant till. Payment stays within the LOOP network. Useful for inter-merchant payments and settling dues.

**Input Schema:**
```json
{
  "receiving_till": "string (required) - Receiving LOOP merchant till number",
  "amount": "string (required) - Amount in KES",
  "reference": "string (required) - Reference associated with receiving till",
  "transaction_id": "string (required) - Your unique reference for this payment"
}
```

**Output Schema:**
```json
{
  "success": "boolean",
  "status": "string - COMPLETED | PENDING | FAILED",
  "transaction_reference": "string",
  "request_reference": "string",
  "response_code": "string - OGW00000 = success",
  "request_id": "string"
}
```

---

#### Tool: `pay_to_mpesa_till`

**LOOP API:** Pay to M-Pesa Till  
**Status:** PUBLISHED  
**Risk:** WRITE  
**Approval:** Policy check required  
**Async:** NO — synchronous

**Description:**  
Pay from your LOOP BIZ account to an M-Pesa buy goods till. Equivalent to scanning a till for a buy-goods payment, initiated programmatically.

**Input Schema:**
```json
{
  "mpesa_till": "string (required) - M-Pesa buy-goods till number",
  "amount": "string (required) - Amount in KES",
  "reference": "string (required) - Reference for this payment",
  "transaction_id": "string (required) - Your unique reference"
}
```

**Output Schema:**
```json
{
  "success": "boolean",
  "status": "string",
  "transaction_reference": "string",
  "response_code": "string - OGW00000 = success"
}
```

---

#### Tool: `pay_to_paybill`

**LOOP API:** Pay To Paybill  
**Status:** PUBLISHED  
**Risk:** WRITE  
**Approval:** Policy check required  
**Async:** NO — synchronous

**Description:**  
Pay a bill from your LOOP till to any M-Pesa paybill. Useful for settling utility bills, vendor invoices, or any obligation accepting M-Pesa paybill.

**Input Schema:**
```json
{
  "paybill_number": "string (required) - M-Pesa paybill business number",
  "account_number": "string (required) - Account reference the paybill expects",
  "amount": "string (required) - Amount in KES",
  "transaction_id": "string (required) - Your unique reference"
}
```

**Output Schema:**
```json
{
  "success": "boolean",
  "status": "string",
  "transaction_reference": "string",
  "response_code": "string - OGW00000 = success"
}
```

---

#### Tool: `send_money_loop`

**LOOP API:** Send Money - Loop  
**Status:** PUBLISHED  
**Risk:** SENSITIVE  
**Approval:** REQUIRES_APPROVAL — direct money movement to external wallet  
**Async:** NO — synchronous, executed immediately

**Description:**  
Send funds from your LOOP BIZ account directly to a recipient's LOOP mobile wallet. By the time HTTP 200 is received, the transfer has already been executed. SENSITIVE operation requiring explicit approval.

**Input Schema:**
```json
{
  "recipient_phone": "string (required) - Recipient LOOP wallet mobile number (2547XXXXXXXX)",
  "amount": "string (required) - Amount in KES",
  "purpose": "string (required) - Reason for the payout",
  "transaction_id": "string (required) - Your unique idempotency reference"
}
```

**Output Schema:**
```json
{
  "success": "boolean",
  "status": "string - COMPLETED",
  "transaction_reference": "string",
  "transfer_order_id": "string - Primary reconciliation key",
  "transfer_ref_no": "string",
  "transfer_status": "string - S = successful",
  "response_code": "string"
}
```

**Policy Checks:**
- Authentication valid
- Amount > 0 and within configured limits
- Recipient phone format valid
- REQUIRES_APPROVAL gate
- Idempotency: transaction_id must not have been previously used

---

#### Tool: `send_money_mpesa`

**LOOP API:** Send Money - M-Pesa  
**Status:** PUBLISHED  
**Risk:** SENSITIVE  
**Approval:** REQUIRES_APPROVAL  
**Async:** NO — synchronous, executed immediately

**Description:**  
Send money from your LOOP BIZ account to a recipient's M-Pesa account. Transfer is executed immediately and synchronously. SENSITIVE operation.

**Input Schema:**
```json
{
  "recipient_phone": "string (required) - Recipient M-Pesa mobile number (254XXXXXXXXX)",
  "amount": "string (required) - Amount in KES",
  "purpose": "string (required) - Reason for the payout",
  "transaction_id": "string (required) - Your unique idempotency reference"
}
```

**Output Schema:**
```json
{
  "success": "boolean",
  "status": "string",
  "transaction_reference": "string",
  "transfer_order_id": "string",
  "transfer_ref_no": "string",
  "transfer_status": "string - S = successful"
}
```

---

#### Tool: `send_money_pesalink`

**LOOP API:** Send Money Pesalink  
**Status:** PUBLISHED  
**Risk:** SENSITIVE  
**Approval:** REQUIRES_APPROVAL  
**Async:** NO — synchronous, executed immediately

**Description:**  
Send money from your LOOP BIZ account to a recipient's bank account via PesaLink, using their mobile number. SENSITIVE operation.

**Input Schema:**
```json
{
  "recipient_phone": "string (required) - Recipient mobile number linked to their bank (254XXXXXXXXX, no leading +)",
  "amount": "string (required) - Amount in KES",
  "purpose": "string (required) - Reason for the payout",
  "transaction_id": "string (required) - Your unique idempotency reference"
}
```

**Output Schema:**
```json
{
  "success": "boolean",
  "status": "string",
  "transaction_reference": "string",
  "transfer_order_id": "string",
  "transfer_status": "string"
}
```

---

### RECONCILIATION Group (Local — No LOOP API)

No LOOP reconciliation API is documented. The following tools operate on authoritative LOOP transaction data pulled via `list_transactions` and `get_transaction_status`.

#### Tool: `reconcile_transactions`

**LOOP API:** Local computation on LOOP data  
**Risk:** READ  
**Approval:** Automatic

**Description:**  
Compare expected transaction records against actual LOOP transaction data. Identifies MATCH, MISMATCH, MISSING, DUPLICATE, and UNKNOWN statuses. Uses authoritative LOOP data — never inferred balances.

**Input Schema:**
```json
{
  "expected_transactions": [
    {
      "reference": "string",
      "amount": "string",
      "currency": "string"
    }
  ],
  "merchant_till": "string (optional)"
}
```

**Output Schema:**
```json
{
  "summary": {
    "total_expected": "integer",
    "matched": "integer",
    "mismatched": "integer",
    "missing": "integer",
    "duplicates": "integer",
    "unknown": "integer"
  },
  "items": [
    {
      "reference": "string",
      "result": "MATCH | MISMATCH | MISSING | DUPLICATE | UNKNOWN",
      "expected_amount": "string",
      "actual_amount": "string",
      "difference": "string",
      "currency": "string",
      "detail": "string"
    }
  ]
}
```

---

### WEBHOOKS Group

#### MCP Resource: `webhook_events`

Not a callable tool — an MCP **resource** that exposes recent webhook events received by the system.

**Resource URI:** `loop://webhooks/events`

**Description:**  
Exposes recent webhook callback events received from LOOP (M-Pesa Prompt completions, LOOP Prompt completions). Read-only.

---

### DEVELOPER TOOLS Group

#### Tool: `validate_loop_integration`

**Risk:** READ  
**Approval:** Automatic

**Description:**  
Run a complete validation of the LOOP integration configuration.  
Equivalent to `loop doctor`.

**Output Schema:**
```json
{
  "overall_status": "READY | PARTIAL | FAILED",
  "checks": {
    "api_url": {"status": "PASS | FAIL | UNKNOWN", "detail": "string"},
    "credentials": {"status": "PASS | FAIL | UNKNOWN", "detail": "string"},
    "environment": {"status": "PASS | FAIL | UNKNOWN", "detail": "string"},
    "authentication": {"status": "PASS | FAIL | UNKNOWN", "detail": "string"},
    "signing": {"status": "PASS | FAIL | UNKNOWN", "detail": "string"},
    "transaction_inquiry": {"status": "PASS | FAIL | UNKNOWN", "detail": "string"},
    "transaction_history": {"status": "PASS | FAIL | UNKNOWN", "detail": "string"},
    "webhook_endpoint": {"status": "PASS | FAIL | UNKNOWN", "detail": "string"}
  },
  "environment": "sandbox | production",
  "timestamp": "string"
}
```

---

#### Tool: `list_loop_capabilities`

**Risk:** READ  
**Approval:** Automatic

**Description:**  
List all available LOOP API capabilities with their MCP tool names, risk levels, and availability status.

---

#### Tool: `get_loop_api_info`

**Risk:** READ  
**Approval:** Automatic

**Description:**  
Get detailed information about a specific LOOP API capability or MCP tool.

---

### MCP PROMPTS

#### Prompt: `loop_payment_integration_guide`

**Description:**  
A reusable prompt that guides developers through integrating LOOP payments into their application. Asks for framework, language, and desired payment flow, then generates a step-by-step integration plan.

---

#### Prompt: `loop_stk_push_guide`

**Description:**  
Step-by-step guide for implementing M-Pesa STK Push (Mpesa Prompt) in a web application, including webhook handling.

---

## Complete MCP Capability Summary

| MCP Tool | LOOP API | Category | Risk | Approval | Sync |
|---|---|---|---|---|---|
| `initiate_mpesa_stk_push` | Mpesa Prompt | COLLECTIONS | WRITE | Policy | Async (webhook) |
| `initiate_loop_prompt` | LOOP Prompt | COLLECTIONS | WRITE | Policy | Async (webhook) |
| `get_transaction_status` | Transaction Inquiry | TRANSACTIONS | READ | Auto | Sync |
| `list_transactions` | Transaction History | TRANSACTIONS | READ | Auto | Sync |
| `pay_to_loop_till` | Pay to LOOP till | PAYMENTS | WRITE | Policy | Sync |
| `pay_to_mpesa_till` | Pay to M-Pesa Till | PAYMENTS | WRITE | Policy | Sync |
| `pay_to_paybill` | Pay To Paybill | PAYMENTS | WRITE | Policy | Sync |
| `send_money_loop` | Send Money - Loop | PAYMENTS | SENSITIVE | Human | Sync |
| `send_money_mpesa` | Send Money - M-Pesa | PAYMENTS | SENSITIVE | Human | Sync |
| `send_money_pesalink` | Send Money Pesalink | PAYMENTS | SENSITIVE | Human | Sync |
| `reconcile_transactions` | Local (uses LOOP data) | RECONCILIATION | READ | Auto | Sync |
| `validate_loop_integration` | Internal | DEVELOPER | READ | Auto | Sync |
| `list_loop_capabilities` | Internal | DEVELOPER | READ | Auto | Sync |
| `get_loop_api_info` | Internal | DEVELOPER | READ | Auto | Sync |

| MCP Resource | Description |
|---|---|
| `loop://webhooks/events` | Recent webhook events |
| `loop://capabilities` | Full capability manifest |
| `loop://docs/{api_name}` | Per-API documentation |

| MCP Prompt | Description |
|---|---|
| `loop_payment_integration_guide` | Full integration guide |
| `loop_stk_push_guide` | STK Push implementation guide |

---

## Policy Engine Decision Matrix

| Tool | Risk | Default Decision | Override |
|---|---|---|---|
| `get_transaction_status` | READ | ALLOW | — |
| `list_transactions` | READ | ALLOW | — |
| `validate_loop_integration` | READ | ALLOW | — |
| `list_loop_capabilities` | READ | ALLOW | — |
| `get_loop_api_info` | READ | ALLOW | — |
| `reconcile_transactions` | READ | ALLOW | — |
| `initiate_mpesa_stk_push` | WRITE | ALLOW (sandbox) | REQUIRES_APPROVAL (production) |
| `initiate_loop_prompt` | WRITE | ALLOW (sandbox) | REQUIRES_APPROVAL (production) |
| `pay_to_loop_till` | WRITE | ALLOW (sandbox) | REQUIRES_APPROVAL (production) |
| `pay_to_mpesa_till` | WRITE | ALLOW (sandbox) | REQUIRES_APPROVAL (production) |
| `pay_to_paybill` | WRITE | ALLOW (sandbox) | REQUIRES_APPROVAL (production) |
| `send_money_loop` | SENSITIVE | REQUIRES_APPROVAL | Always |
| `send_money_mpesa` | SENSITIVE | REQUIRES_APPROVAL | Always |
| `send_money_pesalink` | SENSITIVE | REQUIRES_APPROVAL | Always |

---

## Capabilities NOT Mapped (Undocumented)

The following capabilities have no LOOP API documentation and are therefore not implemented:

| Capability | Status |
|---|---|
| Balance inquiry | [LOOP INFORMATION REQUIRED] |
| Refund / reversal | [LOOP INFORMATION REQUIRED] |
| Settlement reporting | [LOOP INFORMATION REQUIRED] |
| Merchant account management | [LOOP INFORMATION REQUIRED] |
| Till provisioning | [LOOP INFORMATION REQUIRED] |
| Batch payments | [LOOP INFORMATION REQUIRED] |
| Scheduled transfers | [LOOP INFORMATION REQUIRED] |
