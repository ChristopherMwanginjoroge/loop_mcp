"""
LOOP MCP Server — Standards-compliant MCP server using the official MCP Python SDK.

Tools exposed:
  COLLECTIONS:   initiate_mpesa_stk_push, initiate_loop_prompt
  TRANSACTIONS:  get_transaction_status, list_transactions
  PAYMENTS:      pay_to_loop_till, pay_to_mpesa_till, pay_to_paybill,
                 send_money_loop, send_money_mpesa, send_money_pesalink
  RECONCILIATION: reconcile_transactions
  DEVELOPER:     validate_loop_integration, list_loop_capabilities, get_loop_api_info

Architecture:
  MCP Tool → Service Layer → LOOP Adapter → LOOP Sandbox API

Security:
  - Credentials NEVER pass through tool parameters
  - Policy engine gates all WRITE and SENSITIVE operations
  - SENSITIVE operations require explicit human approval
"""
from __future__ import annotations

import json
import logging
from decimal import Decimal
from typing import Any, Optional

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    CallToolRequest,
    CallToolResult,
    ListResourcesRequest,
    ListResourcesResult,
    ListToolsRequest,
    ListToolsResult,
    ReadResourceRequest,
    ReadResourceResult,
    Resource,
    TextContent,
    Tool,
)

from loop.config import get_settings
from loop.errors import (
    LoopError,
    PolicyDeniedError,
    RequiresApprovalError,
)
from loop.signing import verify_test_vector
from mcp_server.service import LoopService

logger = logging.getLogger(__name__)


def create_service() -> LoopService:
    """Create the service layer with all dependencies wired up."""
    from decimal import Decimal

    from loop.adapters.sandbox import SandboxLoopAdapter
    from loop.auth.sandbox import SandboxAuth
    from policy.engine import PolicyEngine

    settings = get_settings()

    # Auth — credentials loaded from environment only
    auth = SandboxAuth(
        consumer_key=settings.loop_consumer_key,
        consumer_secret=settings.loop_consumer_secret,
        token_url=settings.loop_auth_url,
    )

    # Adapter
    adapter = SandboxLoopAdapter(
        auth=auth,
        merchant_till=settings.loop_merchant_till,
        till_secret_key=settings.loop_till_secret_key,
        base_url=settings.loop_api_base_url,
    )

    # Policy engine
    policy = PolicyEngine(
        environment=settings.loop_environment.value,
        max_single_transaction_kes=Decimal("100000"),
        require_approval_above_kes=Decimal("10000"),
    )

    return LoopService(adapter=adapter, policy=policy, settings=settings)


def _ok(data: Any) -> CallToolResult:
    """Create a successful tool result."""
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(data, indent=2, default=str))]
    )


def _error(message: str, code: Optional[str] = None) -> CallToolResult:
    """Create an error tool result."""
    return CallToolResult(
        content=[TextContent(
            type="text",
            text=json.dumps({"error": message, "code": code}, indent=2)
        )],
        isError=True,
    )


def _requires_approval(operation: str, details: dict) -> CallToolResult:
    """Create a requires-approval tool result."""
    return CallToolResult(
        content=[TextContent(
            type="text",
            text=json.dumps({
                "requires_approval": True,
                "operation": operation,
                "message": f"Operation '{operation}' requires explicit human approval before proceeding.",
                "details": details,
                "instruction": (
                    "To proceed, call this tool again with human_approved=true "
                    "after confirming the operation with the user."
                ),
            }, indent=2)
        )],
    )


async def run_server() -> None:
    """Run the LOOP MCP server."""
    settings = get_settings()
    logger.info("Starting LOOP MCP Server (environment=%s)", settings.loop_environment.value)

    # Verify signing implementation on startup
    if not verify_test_vector():
        logger.error("HMAC-SHA256 signing test vector mismatch — signing is broken!")
        raise RuntimeError("Signing implementation is incorrect — cannot start safely")
    logger.info("HMAC-SHA256 signing test vector verified ✓")

    service = create_service()
    server = Server("loop-mcp-server")

    @server.list_tools()
    async def handle_list_tools(request: ListToolsRequest) -> ListToolsResult:
        return ListToolsResult(tools=[
            # ---- COLLECTIONS ----
            Tool(
                name="initiate_mpesa_stk_push",
                description=(
                    "Initiate an M-Pesa STK Push payment request to a customer's phone. "
                    "The customer receives a prompt on their device and must approve. "
                    "Payment outcome is confirmed asynchronously via webhook. "
                    "WRITE operation — requires policy approval. "
                    "Source: LOOP Mpesa Prompt API v2.0 (NEO_MRCHNT_STK)"
                ),
                inputSchema={
                    "type": "object",
                    "required": ["customer_phone", "amount", "external_reference"],
                    "properties": {
                        "customer_phone": {
                            "type": "string",
                            "description": "Customer M-Pesa mobile number (07XXXXXXXX or 2547XXXXXXXX)",
                        },
                        "amount": {
                            "type": "string",
                            "description": "Amount in KES (e.g. '500')",
                        },
                        "external_reference": {
                            "type": "string",
                            "description": "Your unique reference for reconciliation",
                        },
                        "callback_url": {
                            "type": "string",
                            "description": "Override webhook callback URL (optional)",
                        },
                        "human_approved": {
                            "type": "boolean",
                            "description": "Set to true after obtaining explicit human confirmation",
                            "default": False,
                        },
                    },
                },
            ),
            Tool(
                name="initiate_loop_prompt",
                description=(
                    "Send a LOOP Request-to-Pay (RTP) prompt to a customer's LOOP mobile app. "
                    "WRITE operation. Note: LOOP Prompt API is PROTOTYPED status. "
                    "Source: LOOP Prompt API v2 (NEO_MRCHNT_RTP)"
                ),
                inputSchema={
                    "type": "object",
                    "required": ["customer_phone", "amount", "reason"],
                    "properties": {
                        "customer_phone": {"type": "string"},
                        "amount": {"type": "string"},
                        "reason": {
                            "type": "string",
                            "description": "Reason shown to customer on the prompt",
                        },
                        "callback_url": {"type": "string"},
                        "human_approved": {"type": "boolean", "default": False},
                    },
                },
            ),
            # ---- TRANSACTIONS ----
            Tool(
                name="get_transaction_status",
                description=(
                    "Look up the current status of a LOOP transaction by its reference. "
                    "Returns COMPLETED, FAILED, or PENDING. "
                    "When finalState is true, the status is terminal — stop polling. "
                    "READ operation — no policy gate. "
                    "Source: LOOP Merchant Transaction Inquiry API v1.0.0 (MRCHNT_TXN_INQUIRY)"
                ),
                inputSchema={
                    "type": "object",
                    "required": ["transaction_reference"],
                    "properties": {
                        "transaction_reference": {
                            "type": "string",
                            "description": "The txnReference of the original transaction",
                        },
                        "merchant_till": {
                            "type": "string",
                            "description": "Till that processed the transaction (uses default if not set)",
                        },
                    },
                },
            ),
            Tool(
                name="list_transactions",
                description=(
                    "Retrieve recent transaction history for a merchant till. "
                    "Returns transactions most-recent-first with status and amounts. "
                    "READ operation — no policy gate. "
                    "Source: LOOP MerchantTransactionHistory API v1.0.0 (MRCHNT_TXN_HISTORY)"
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "limit": {
                            "type": "integer",
                            "description": "Maximum transactions to return (default 10, max 100)",
                            "default": 10,
                        },
                        "merchant_till": {"type": "string"},
                    },
                },
            ),
            # ---- PAYMENTS ----
            Tool(
                name="pay_to_loop_till",
                description=(
                    "Pay from your LOOP till to another LOOP merchant till. "
                    "WRITE operation. Fully synchronous. "
                    "Source: LOOP Pay to LOOP till API v1.0 (MRCHNT_PAYMENTS)"
                ),
                inputSchema={
                    "type": "object",
                    "required": ["receiving_till", "amount", "reference", "transaction_id"],
                    "properties": {
                        "receiving_till": {"type": "string"},
                        "amount": {"type": "string"},
                        "reference": {"type": "string"},
                        "transaction_id": {"type": "string", "description": "Unique idempotency key"},
                        "human_approved": {"type": "boolean", "default": False},
                    },
                },
            ),
            Tool(
                name="pay_to_mpesa_till",
                description=(
                    "Pay from LOOP BIZ to an M-Pesa buy goods till. "
                    "WRITE operation. Fully synchronous — no callback. "
                    "Source: LOOP Pay to M-Pesa Till API v1.0 (MRCHNT_PAYMENTS)"
                ),
                inputSchema={
                    "type": "object",
                    "required": ["mpesa_till", "amount", "reference", "transaction_id"],
                    "properties": {
                        "mpesa_till": {"type": "string"},
                        "amount": {"type": "string"},
                        "reference": {"type": "string"},
                        "transaction_id": {"type": "string"},
                        "human_approved": {"type": "boolean", "default": False},
                    },
                },
            ),
            Tool(
                name="pay_to_paybill",
                description=(
                    "Pay from LOOP till to an M-Pesa paybill. "
                    "WRITE operation. Fully synchronous — no callback. "
                    "Source: LOOP Pay To Paybill API v1.0 (MRCHNT_PAYMENTS)"
                ),
                inputSchema={
                    "type": "object",
                    "required": ["paybill_number", "account_number", "amount", "transaction_id"],
                    "properties": {
                        "paybill_number": {"type": "string"},
                        "account_number": {"type": "string"},
                        "amount": {"type": "string"},
                        "transaction_id": {"type": "string"},
                        "human_approved": {"type": "boolean", "default": False},
                    },
                },
            ),
            Tool(
                name="send_money_loop",
                description=(
                    "SENSITIVE: Send money from LOOP BIZ account to a recipient's LOOP wallet. "
                    "Transfer is executed immediately and synchronously. "
                    "REQUIRES EXPLICIT HUMAN APPROVAL. "
                    "Source: LOOP Send Money - Loop API v1.0 (MRCHNT_SENDMONEY, channel=LOOP)"
                ),
                inputSchema={
                    "type": "object",
                    "required": ["recipient_phone", "amount", "purpose", "transaction_id"],
                    "properties": {
                        "recipient_phone": {"type": "string"},
                        "amount": {"type": "string"},
                        "purpose": {"type": "string"},
                        "transaction_id": {"type": "string", "description": "Unique idempotency key"},
                        "human_approved": {
                            "type": "boolean",
                            "description": "MUST be true — set only after explicit user confirmation",
                            "default": False,
                        },
                    },
                },
            ),
            Tool(
                name="send_money_mpesa",
                description=(
                    "SENSITIVE: Send money from LOOP BIZ account to a recipient's M-Pesa account. "
                    "Transfer is executed immediately and synchronously. "
                    "REQUIRES EXPLICIT HUMAN APPROVAL. "
                    "Source: LOOP Send Money - M-Pesa API v1.0 (MRCHNT_SENDMONEY, channel=MPESA)"
                ),
                inputSchema={
                    "type": "object",
                    "required": ["recipient_phone", "amount", "purpose", "transaction_id"],
                    "properties": {
                        "recipient_phone": {"type": "string"},
                        "amount": {"type": "string"},
                        "purpose": {"type": "string"},
                        "transaction_id": {"type": "string"},
                        "human_approved": {"type": "boolean", "default": False},
                    },
                },
            ),
            Tool(
                name="send_money_pesalink",
                description=(
                    "SENSITIVE: Send money from LOOP BIZ account to a bank account via PesaLink. "
                    "Transfer is executed immediately and synchronously. "
                    "REQUIRES EXPLICIT HUMAN APPROVAL. "
                    "Source: LOOP Send Money Pesalink API v1.0 (MRCHNT_SENDMONEY, channel=PESALINK)"
                ),
                inputSchema={
                    "type": "object",
                    "required": ["recipient_phone", "amount", "purpose", "transaction_id"],
                    "properties": {
                        "recipient_phone": {"type": "string"},
                        "amount": {"type": "string"},
                        "purpose": {"type": "string"},
                        "transaction_id": {"type": "string"},
                        "human_approved": {"type": "boolean", "default": False},
                    },
                },
            ),
            # ---- RECONCILIATION ----
            Tool(
                name="reconcile_transactions",
                description=(
                    "Reconcile expected transactions against actual LOOP transaction data. "
                    "Identifies MATCH, MISMATCH, MISSING, DUPLICATE, UNKNOWN. "
                    "READ operation — uses authoritative LOOP data only. "
                    "Local computation — no LOOP reconciliation API is documented."
                ),
                inputSchema={
                    "type": "object",
                    "required": ["expected_transactions"],
                    "properties": {
                        "expected_transactions": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "required": ["reference", "amount"],
                                "properties": {
                                    "reference": {"type": "string"},
                                    "amount": {"type": "string"},
                                    "currency": {"type": "string", "default": "KES"},
                                },
                            },
                        },
                        "merchant_till": {"type": "string"},
                    },
                },
            ),
            # ---- DEVELOPER TOOLS ----
            Tool(
                name="validate_loop_integration",
                description=(
                    "Run a complete validation of the LOOP integration configuration. "
                    "Equivalent to 'loop doctor'. "
                    "READ operation — safe to run anytime."
                ),
                inputSchema={"type": "object", "properties": {}},
            ),
            Tool(
                name="list_loop_capabilities",
                description=(
                    "List all available LOOP API capabilities with risk levels and availability. "
                    "Based on official LOOP API documentation."
                ),
                inputSchema={"type": "object", "properties": {}},
            ),
            Tool(
                name="get_loop_api_info",
                description="Get detailed information about a specific LOOP API capability.",
                inputSchema={
                    "type": "object",
                    "required": ["capability_name"],
                    "properties": {
                        "capability_name": {
                            "type": "string",
                            "description": "Name of the API or MCP tool to look up",
                        },
                    },
                },
            ),
        ])

    @server.call_tool()
    async def handle_call_tool(request: CallToolRequest) -> CallToolResult:
        tool_name = request.params.name
        args = request.params.arguments or {}

        logger.info("MCP tool call: %s args_keys=%s", tool_name, list(args.keys()))

        try:
            if tool_name == "initiate_mpesa_stk_push":
                result = await service.initiate_mpesa_stk_push(
                    customer_phone=args["customer_phone"],
                    amount=args["amount"],
                    external_reference=args["external_reference"],
                    callback_url=args.get("callback_url"),
                    human_approved=bool(args.get("human_approved", False)),
                )
                return _ok(result)

            elif tool_name == "initiate_loop_prompt":
                result = await service.initiate_loop_prompt(
                    customer_phone=args["customer_phone"],
                    amount=args["amount"],
                    reason=args["reason"],
                    callback_url=args.get("callback_url"),
                    human_approved=bool(args.get("human_approved", False)),
                )
                return _ok(result)

            elif tool_name == "get_transaction_status":
                result = await service.get_transaction_status(
                    transaction_reference=args["transaction_reference"],
                    merchant_till=args.get("merchant_till"),
                )
                return _ok(result)

            elif tool_name == "list_transactions":
                result = await service.list_transactions(
                    limit=int(args.get("limit", 10)),
                    merchant_till=args.get("merchant_till"),
                )
                return _ok(result)

            elif tool_name == "pay_to_loop_till":
                result = await service.pay_to_loop_till(
                    receiving_till=args["receiving_till"],
                    amount=args["amount"],
                    reference=args["reference"],
                    transaction_id=args["transaction_id"],
                    human_approved=bool(args.get("human_approved", False)),
                )
                return _ok(result)

            elif tool_name == "pay_to_mpesa_till":
                result = await service.pay_to_mpesa_till(
                    mpesa_till=args["mpesa_till"],
                    amount=args["amount"],
                    reference=args["reference"],
                    transaction_id=args["transaction_id"],
                    human_approved=bool(args.get("human_approved", False)),
                )
                return _ok(result)

            elif tool_name == "pay_to_paybill":
                result = await service.pay_to_paybill(
                    paybill_number=args["paybill_number"],
                    account_number=args["account_number"],
                    amount=args["amount"],
                    transaction_id=args["transaction_id"],
                    human_approved=bool(args.get("human_approved", False)),
                )
                return _ok(result)

            elif tool_name == "send_money_loop":
                result = await service.send_money_loop(
                    recipient_phone=args["recipient_phone"],
                    amount=args["amount"],
                    purpose=args["purpose"],
                    transaction_id=args["transaction_id"],
                    human_approved=bool(args.get("human_approved", False)),
                )
                return _ok(result)

            elif tool_name == "send_money_mpesa":
                result = await service.send_money_mpesa(
                    recipient_phone=args["recipient_phone"],
                    amount=args["amount"],
                    purpose=args["purpose"],
                    transaction_id=args["transaction_id"],
                    human_approved=bool(args.get("human_approved", False)),
                )
                return _ok(result)

            elif tool_name == "send_money_pesalink":
                result = await service.send_money_pesalink(
                    recipient_phone=args["recipient_phone"],
                    amount=args["amount"],
                    purpose=args["purpose"],
                    transaction_id=args["transaction_id"],
                    human_approved=bool(args.get("human_approved", False)),
                )
                return _ok(result)

            elif tool_name == "reconcile_transactions":
                result = await _reconcile(
                    service=service,
                    expected=args["expected_transactions"],
                    merchant_till=args.get("merchant_till"),
                )
                return _ok(result)

            elif tool_name == "validate_loop_integration":
                result = await service.validate_loop_integration()
                return _ok(result)

            elif tool_name == "list_loop_capabilities":
                result = service.list_loop_capabilities()
                return _ok(result)

            elif tool_name == "get_loop_api_info":
                result = _get_api_info(args["capability_name"])
                return _ok(result)

            else:
                return _error(f"Unknown tool: {tool_name}", code="UNKNOWN_TOOL")

        except RequiresApprovalError as exc:
            return _requires_approval(exc.operation, exc.approval_details)
        except PolicyDeniedError as exc:
            return _error(str(exc), code="POLICY_DENIED")
        except LoopError as exc:
            return _error(exc.message, code=exc.code.value)
        except Exception as exc:
            logger.exception("Unexpected error in tool %s", tool_name)
            return _error(f"Internal error: {exc}", code="INTERNAL_ERROR")

    @server.list_resources()
    async def handle_list_resources(request: ListResourcesRequest) -> ListResourcesResult:
        return ListResourcesResult(resources=[
            Resource(
                uri="loop://capabilities",
                name="LOOP API Capabilities",
                description="Complete list of available LOOP API capabilities",
                mimeType="application/json",
            ),
        ])

    @server.read_resource()
    async def handle_read_resource(request: ReadResourceRequest) -> ReadResourceResult:
        uri = str(request.params.uri)
        if uri == "loop://capabilities":
            caps = service.list_loop_capabilities()
            return ReadResourceResult(
                contents=[TextContent(type="text", text=json.dumps(caps, indent=2))]
            )
        return ReadResourceResult(
            contents=[TextContent(type="text", text=json.dumps({"error": f"Unknown resource: {uri}"}))]
        )

    async with stdio_server() as streams:
        await server.run(streams[0], streams[1], server.create_initialization_options())


async def _reconcile(
    service: LoopService,
    expected: list[dict],
    merchant_till: Optional[str] = None,
) -> dict:
    """Local reconciliation against LOOP transaction data."""
    # Fetch actual transactions from LOOP
    actual_data = await service.list_transactions(
        limit=min(len(expected) * 2 + 20, 100),
        merchant_till=merchant_till,
    )
    actual_by_ref = {
        tx["transaction_reference"]: tx
        for tx in actual_data.get("transactions", [])
        if tx.get("transaction_reference")
    }

    items = []
    matched = mismatched = missing = duplicates = unknown = 0

    seen_refs: set[str] = set()
    for exp in expected:
        ref = exp.get("reference", "")
        exp_amount = str(exp.get("amount", ""))
        currency = exp.get("currency", "KES")

        if ref in seen_refs:
            duplicates += 1
            items.append({
                "reference": ref,
                "result": "DUPLICATE",
                "expected_amount": exp_amount,
                "actual_amount": None,
                "difference": None,
                "currency": currency,
                "detail": "Reference appears more than once in expected list",
            })
            continue
        seen_refs.add(ref)

        if ref not in actual_by_ref:
            missing += 1
            items.append({
                "reference": ref,
                "result": "MISSING",
                "expected_amount": exp_amount,
                "actual_amount": None,
                "difference": None,
                "currency": currency,
                "detail": "Transaction not found in LOOP history",
            })
            continue

        actual = actual_by_ref[ref]
        actual_amount = str(actual.get("amount", ""))
        actual_status = actual.get("status", "")

        if actual_status == "PENDING":
            unknown += 1
            items.append({
                "reference": ref,
                "result": "UNKNOWN",
                "expected_amount": exp_amount,
                "actual_amount": actual_amount,
                "difference": None,
                "currency": currency,
                "detail": "Transaction is still PENDING — finalState is false",
            })
            continue

        try:
            diff = Decimal(exp_amount) - Decimal(actual_amount)
            if diff == 0:
                matched += 1
                result = "MATCH"
                detail = "Amounts match"
            else:
                mismatched += 1
                result = "MISMATCH"
                detail = f"Expected {exp_amount}, actual {actual_amount}, difference {diff}"
        except Exception:
            unknown += 1
            result = "UNKNOWN"
            diff = None
            detail = f"Could not compare amounts: expected={exp_amount!r}, actual={actual_amount!r}"

        items.append({
            "reference": ref,
            "result": result,
            "expected_amount": exp_amount,
            "actual_amount": actual_amount,
            "difference": str(diff) if diff is not None else None,
            "currency": currency,
            "detail": detail,
        })

    return {
        "summary": {
            "total_expected": len(expected),
            "matched": matched,
            "mismatched": mismatched,
            "missing": missing,
            "duplicates": duplicates,
            "unknown": unknown,
        },
        "items": items,
        "data_source": "REAL LOOP SANDBOX",
        "note": "Reconciliation uses authoritative LOOP transaction data — not simulated",
    }


def _get_api_info(capability_name: str) -> dict:
    """Return info about a specific LOOP capability."""
    from policy.engine import TOOL_RISK_MAP

    capability_name_lower = capability_name.lower().replace("-", "_").replace(" ", "_")

    API_INFO = {
        "initiate_mpesa_stk_push": {
            "name": "initiate_mpesa_stk_push",
            "loop_api": "Mpesa Prompt (LOOP M-Pesa Prompt)",
            "loop_api_version": "2.0",
            "endpoint": "POST /mpesa-prompt/2.0/services/process-request",
            "service_code": "NEO_MRCHNT_STK",
            "async": True,
            "webhook": True,
            "status": "PUBLISHED",
        },
        "get_transaction_status": {
            "name": "get_transaction_status",
            "loop_api": "Merchant Transaction Inquiry",
            "loop_api_version": "1.0.0",
            "endpoint": "POST /transaction-inquiry/1.0.0/services/process-request",
            "service_code": "MRCHNT_TXN_INQUIRY",
            "async": False,
            "webhook": False,
            "status": "PUBLISHED",
        },
        "list_transactions": {
            "name": "list_transactions",
            "loop_api": "MerchantTransactionHistory",
            "loop_api_version": "1.0.0",
            "endpoint": "POST /transaction-history/1.0.0/services/process-request",
            "service_code": "MRCHNT_TXN_HISTORY",
            "async": False,
            "webhook": False,
            "status": "PUBLISHED",
        },
        "send_money_loop": {
            "name": "send_money_loop",
            "loop_api": "Send Money - Loop",
            "loop_api_version": "1.0",
            "endpoint": "POST /send-money-loop/1.0/services/process-service-request2",
            "service_code": "MRCHNT_SENDMONEY",
            "channel": "LOOP",
            "async": False,
            "webhook": False,
            "status": "PUBLISHED",
        },
        "send_money_mpesa": {
            "name": "send_money_mpesa",
            "loop_api": "Send Money - M-Pesa",
            "loop_api_version": "1.0",
            "endpoint": "POST /send-money-mpesa/1.0/services/process-request",
            "service_code": "MRCHNT_SENDMONEY",
            "channel": "MPESA",
            "async": False,
            "webhook": False,
            "status": "PUBLISHED",
        },
        "send_money_pesalink": {
            "name": "send_money_pesalink",
            "loop_api": "Send Money Pesalink",
            "loop_api_version": "1.0",
            "endpoint": "POST /send-money-pesalink/1.0/services/process-request",
            "service_code": "MRCHNT_SENDMONEY",
            "channel": "PESALINK",
            "async": False,
            "webhook": False,
            "status": "PUBLISHED",
        },
    }

    info = API_INFO.get(capability_name_lower)
    if info:
        risk = TOOL_RISK_MAP.get(capability_name_lower)
        if risk:
            info["risk_level"] = risk.value
        return info

    return {
        "error": f"No API info found for: {capability_name}",
        "available_capabilities": list(TOOL_RISK_MAP.keys()),
    }
