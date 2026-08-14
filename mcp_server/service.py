"""
Service layer — bridges MCP tools to the LOOP Adapter.

MCP Tool → Service → LoopAdapter → LOOP API

This layer handles:
- Idempotency key generation and tracking
- Audit logging
- Error mapping
- Response normalization
"""
from __future__ import annotations

import logging
import uuid
from typing import Any, Optional

from loop.adapters.base import BaseLoopAdapter
from loop.config import Settings
from loop.errors import ConfigurationError
from loop.signing import verify_test_vector
from policy.engine import PolicyEngine

logger = logging.getLogger(__name__)


class LoopService:
    """
    Service layer that MCP tools call.
    Never exposes the adapter or credentials directly to MCP.
    """

    def __init__(
        self,
        adapter: BaseLoopAdapter,
        policy: PolicyEngine,
        settings: Settings,
    ) -> None:
        self._adapter = adapter
        self._policy = policy
        self._settings = settings
        self._used_references: set[str] = set()  # In-memory idempotency (use DB in production)

    def _generate_txn_reference(self) -> str:
        """Generate a fresh UUID v4 as transaction reference."""
        return str(uuid.uuid4()).lower()

    def _check_idempotency(self, reference: str) -> bool:
        """Return True if reference is fresh (not previously used)."""
        if reference in self._used_references:
            return False
        self._used_references.add(reference)
        return True

    # ------------------------------------------------------------------ #
    # COLLECTIONS
    # ------------------------------------------------------------------ #

    async def initiate_mpesa_stk_push(
        self,
        customer_phone: str,
        amount: str,
        external_reference: str,
        callback_url: Optional[str] = None,
        human_approved: bool = False,
    ) -> dict[str, Any]:
        """Initiate M-Pesa STK Push with policy check."""
        self._settings.require_loop_credentials()

        result = self._policy.require_allow(
            "initiate_mpesa_stk_push",
            {"amount": amount, "merchant_till": self._settings.loop_merchant_till},
            authenticated=True,
            human_approved=human_approved,
        )

        txn_ref = self._generate_txn_reference()
        cb_url = callback_url or self._settings.loop_webhook_callback_url

        if not cb_url:
            raise ConfigurationError(
                "LOOP_WEBHOOK_CALLBACK_URL must be set for async payment operations. "
                "See docs/HUMAN_INPUT_REQUIRED.md"
            )

        data = await self._adapter.initiate_mpesa_stk_push(
            till_no=self._settings.loop_merchant_till,
            customer_phone=customer_phone,
            amount=amount,
            external_reference=external_reference,
            callback_url=cb_url,
            txn_reference=txn_ref,
        )

        logger.info(
            "initiate_mpesa_stk_push: txn_ref=%s status=%s",
            txn_ref,
            data.service_transaction_status,
        )

        return {
            "success": data.service_transaction_status == "COMPLETED",
            "status": data.service_transaction_status,
            "transaction_reference": txn_ref,
            "request_reference": data.request_reference,
            "loop_transaction_reference": (
                data.response.transaction_ref if data.response else None
            ),
            "loop_ref_no": (
                data.response.response_details.loop_ref_no
                if data.response and data.response.response_details
                else None
            ),
            "message": "STK Push initiated — awaiting customer approval via callback",
            "policy_decision": result.decision.value,
        }

    async def initiate_loop_prompt(
        self,
        customer_phone: str,
        amount: str,
        reason: str,
        callback_url: Optional[str] = None,
        human_approved: bool = False,
    ) -> dict[str, Any]:
        """Initiate LOOP RTP prompt with policy check."""
        self._settings.require_loop_credentials()

        result = self._policy.require_allow(
            "initiate_loop_prompt",
            {"amount": amount, "merchant_till": self._settings.loop_merchant_till},
            authenticated=True,
            human_approved=human_approved,
        )

        txn_ref = self._generate_txn_reference()
        cb_url = callback_url or self._settings.loop_webhook_callback_url

        if not cb_url:
            raise ConfigurationError(
                "LOOP_WEBHOOK_CALLBACK_URL must be set for async payment operations."
            )

        data = await self._adapter.initiate_loop_prompt(
            merchant_till=self._settings.loop_merchant_till,
            customer_phone=customer_phone,
            amount=amount,
            reason=reason,
            callback_url=cb_url,
            txn_reference=txn_ref,
        )

        return {
            "success": data.service_transaction_status == "COMPLETED",
            "status": data.service_transaction_status,
            "transaction_reference": txn_ref,
            "request_reference": data.request_reference,
            "note": "LOOP Prompt API is PROTOTYPED — may have limited sandbox availability",
            "policy_decision": result.decision.value,
        }

    # ------------------------------------------------------------------ #
    # TRANSACTIONS
    # ------------------------------------------------------------------ #

    async def get_transaction_status(
        self,
        transaction_reference: str,
        merchant_till: Optional[str] = None,
    ) -> dict[str, Any]:
        """Look up transaction status — READ operation."""
        self._settings.require_loop_credentials()

        self._policy.require_allow(
            "get_transaction_status",
            {"merchant_till": merchant_till or self._settings.loop_merchant_till},
            authenticated=True,
        )

        till = merchant_till or self._settings.loop_merchant_till
        inquiry_ref = self._generate_txn_reference()

        data = await self._adapter.get_transaction_status(
            merchant_till=till,
            original_txn_reference=transaction_reference,
            inquiry_txn_reference=inquiry_ref,
        )

        response = data.response
        return {
            "transaction_reference": transaction_reference,
            "status": response.status if response else None,
            "final_state": response.final_state if response else None,
            "amount": response.amount if response else None,
            "currency": response.currency if response else None,
            "result_code": response.result_code if response else None,
            "result_description": response.result_desc if response else None,
            "initiated_at": response.initiated_at if response else None,
            "last_updated_at": response.last_updated_at if response else None,
            "till_no": response.till_no if response else None,
            "customer_mobile": response.msisdn if response else None,
        }

    async def list_transactions(
        self,
        limit: int = 10,
        merchant_till: Optional[str] = None,
    ) -> dict[str, Any]:
        """Retrieve transaction history — READ operation."""
        self._settings.require_loop_credentials()

        self._policy.require_allow(
            "list_transactions",
            {"merchant_till": merchant_till or self._settings.loop_merchant_till},
            authenticated=True,
        )

        till = merchant_till or self._settings.loop_merchant_till
        txn_ref = self._generate_txn_reference()

        data = await self._adapter.list_transactions(
            merchant_till=till,
            limit=max(1, min(limit, 100)),
            txn_reference=txn_ref,
        )

        response = data.response
        transactions = []
        if response and response.transactions:
            for tx in response.transactions:
                transactions.append({
                    "transaction_reference": tx.txn_reference,
                    "status": tx.status,
                    "final_state": tx.final_state,
                    "amount": tx.amount,
                    "currency": tx.currency,
                    "customer_mobile": tx.msisdn,
                    "initiated_at": tx.initiated_at,
                    "last_updated_at": tx.last_updated_at,
                    "result_code": tx.result_code,
                    "result_description": tx.result_desc,
                })

        return {
            "till_no": till,
            "count": response.count if response else 0,
            "limit": limit,
            "transactions": transactions,
        }

    # ------------------------------------------------------------------ #
    # PAYMENTS
    # ------------------------------------------------------------------ #

    async def pay_to_loop_till(
        self,
        receiving_till: str,
        amount: str,
        reference: str,
        transaction_id: str,
        human_approved: bool = False,
    ) -> dict[str, Any]:
        """Pay to LOOP merchant till."""
        self._settings.require_loop_credentials()

        if not self._check_idempotency(transaction_id):
            from loop.errors import DuplicateReferenceError
            raise DuplicateReferenceError(transaction_id)

        result = self._policy.require_allow(
            "pay_to_loop_till",
            {"amount": amount, "merchant_till": self._settings.loop_merchant_till},
            authenticated=True,
            human_approved=human_approved,
        )

        data = await self._adapter.pay_to_loop_till(
            merchant_till=self._settings.loop_merchant_till,
            receiving_till=receiving_till,
            account_number=reference,
            amount=amount,
            txn_reference=transaction_id,
        )

        resp = data.response
        details = resp.response_details if resp else None
        return {
            "success": (details.rsp_code == "OGW00000") if details else (data.service_transaction_status == "COMPLETED"),
            "status": data.service_transaction_status,
            "transaction_reference": transaction_id,
            "request_reference": data.request_reference,
            "response_code": details.rsp_code if details else None,
            "request_id": details.request_id if details else None,
            "policy_decision": result.decision.value,
        }

    async def pay_to_mpesa_till(
        self,
        mpesa_till: str,
        amount: str,
        reference: str,
        transaction_id: str,
        human_approved: bool = False,
    ) -> dict[str, Any]:
        """Pay to M-Pesa buy goods till."""
        self._settings.require_loop_credentials()

        if not self._check_idempotency(transaction_id):
            from loop.errors import DuplicateReferenceError
            raise DuplicateReferenceError(transaction_id)

        result = self._policy.require_allow(
            "pay_to_mpesa_till",
            {"amount": amount, "merchant_till": self._settings.loop_merchant_till},
            authenticated=True,
            human_approved=human_approved,
        )

        data = await self._adapter.pay_to_mpesa_till(
            merchant_till=self._settings.loop_merchant_till,
            mpesa_till=mpesa_till,
            account_number=reference,
            amount=amount,
            txn_reference=transaction_id,
        )

        resp = data.response
        details = resp.response_details if resp else None
        return {
            "success": (details.rsp_code == "OGW00000") if details else False,
            "status": data.service_transaction_status,
            "transaction_reference": transaction_id,
            "request_reference": data.request_reference,
            "response_code": details.rsp_code if details else None,
            "policy_decision": result.decision.value,
        }

    async def pay_to_paybill(
        self,
        paybill_number: str,
        account_number: str,
        amount: str,
        transaction_id: str,
        human_approved: bool = False,
    ) -> dict[str, Any]:
        """Pay to M-Pesa paybill."""
        self._settings.require_loop_credentials()

        if not self._check_idempotency(transaction_id):
            from loop.errors import DuplicateReferenceError
            raise DuplicateReferenceError(transaction_id)

        result = self._policy.require_allow(
            "pay_to_paybill",
            {"amount": amount, "merchant_till": self._settings.loop_merchant_till},
            authenticated=True,
            human_approved=human_approved,
        )

        data = await self._adapter.pay_to_paybill(
            merchant_till=self._settings.loop_merchant_till,
            paybill_number=paybill_number,
            account_number=account_number,
            amount=amount,
            txn_reference=transaction_id,
        )

        resp = data.response
        details = resp.response_details if resp else None
        return {
            "success": (details.rsp_code == "OGW00000") if details else False,
            "status": data.service_transaction_status,
            "transaction_reference": transaction_id,
            "request_reference": data.request_reference,
            "response_code": details.rsp_code if details else None,
            "policy_decision": result.decision.value,
        }

    async def send_money_loop(
        self,
        recipient_phone: str,
        amount: str,
        purpose: str,
        transaction_id: str,
        human_approved: bool = False,
    ) -> dict[str, Any]:
        """Send money to LOOP wallet — SENSITIVE, requires approval."""
        self._settings.require_loop_credentials()

        if not self._check_idempotency(transaction_id):
            from loop.errors import DuplicateReferenceError
            raise DuplicateReferenceError(transaction_id)

        result = self._policy.require_allow(
            "send_money_loop",
            {"amount": amount, "merchant_till": self._settings.loop_merchant_till},
            authenticated=True,
            human_approved=human_approved,
        )

        data = await self._adapter.send_money_loop(
            merchant_till=self._settings.loop_merchant_till,
            recipient_phone=recipient_phone,
            amount=amount,
            purpose=purpose,
            txn_reference=transaction_id,
        )

        resp = data.response
        return {
            "success": resp.transfer_status == "S" if resp else False,
            "status": data.service_transaction_status,
            "transaction_reference": transaction_id,
            "transfer_order_id": resp.transfer_order_id if resp else None,
            "transfer_ref_no": resp.transfer_ref_no if resp else None,
            "transfer_status": resp.transfer_status if resp else None,
            "policy_decision": result.decision.value,
        }

    async def send_money_mpesa(
        self,
        recipient_phone: str,
        amount: str,
        purpose: str,
        transaction_id: str,
        human_approved: bool = False,
    ) -> dict[str, Any]:
        """Send money to M-Pesa account — SENSITIVE, requires approval."""
        self._settings.require_loop_credentials()

        if not self._check_idempotency(transaction_id):
            from loop.errors import DuplicateReferenceError
            raise DuplicateReferenceError(transaction_id)

        result = self._policy.require_allow(
            "send_money_mpesa",
            {"amount": amount, "merchant_till": self._settings.loop_merchant_till},
            authenticated=True,
            human_approved=human_approved,
        )

        data = await self._adapter.send_money_mpesa(
            merchant_till=self._settings.loop_merchant_till,
            recipient_phone=recipient_phone,
            amount=amount,
            purpose=purpose,
            txn_reference=transaction_id,
        )

        resp = data.response
        return {
            "success": resp.transfer_status == "S" if resp else False,
            "status": data.service_transaction_status,
            "transaction_reference": transaction_id,
            "transfer_order_id": resp.transfer_order_id if resp else None,
            "transfer_status": resp.transfer_status if resp else None,
            "policy_decision": result.decision.value,
        }

    async def send_money_pesalink(
        self,
        recipient_phone: str,
        amount: str,
        purpose: str,
        transaction_id: str,
        human_approved: bool = False,
    ) -> dict[str, Any]:
        """Send money via PesaLink — SENSITIVE, requires approval."""
        self._settings.require_loop_credentials()

        if not self._check_idempotency(transaction_id):
            from loop.errors import DuplicateReferenceError
            raise DuplicateReferenceError(transaction_id)

        result = self._policy.require_allow(
            "send_money_pesalink",
            {"amount": amount, "merchant_till": self._settings.loop_merchant_till},
            authenticated=True,
            human_approved=human_approved,
        )

        data = await self._adapter.send_money_pesalink(
            merchant_till=self._settings.loop_merchant_till,
            recipient_phone=recipient_phone,
            amount=amount,
            purpose=purpose,
            txn_reference=transaction_id,
        )

        resp = data.response
        return {
            "success": resp.transfer_status == "S" if resp else False,
            "status": data.service_transaction_status,
            "transaction_reference": transaction_id,
            "transfer_order_id": resp.transfer_order_id if resp else None,
            "transfer_status": resp.transfer_status if resp else None,
            "policy_decision": result.decision.value,
        }

    # ------------------------------------------------------------------ #
    # DEVELOPER TOOLS
    # ------------------------------------------------------------------ #

    async def validate_loop_integration(self) -> dict[str, Any]:
        """Run integration health checks — loop doctor."""
        checks = {}

        # Check signing implementation
        signing_ok = verify_test_vector()
        checks["signing_implementation"] = {
            "status": "PASS" if signing_ok else "FAIL",
            "detail": (
                "HMAC-SHA256 signing matches documented test vector"
                if signing_ok
                else "HMAC-SHA256 signing does NOT match test vector — check implementation"
            ),
        }

        # Check configuration
        has_creds = self._settings.has_loop_credentials
        checks["credentials_configured"] = {
            "status": "PASS" if has_creds else "FAIL",
            "detail": (
                "All LOOP credentials are set"
                if has_creds
                else "Missing LOOP credentials — see docs/HUMAN_INPUT_REQUIRED.md"
            ),
        }

        checks["api_url"] = {
            "status": "PASS",
            "detail": f"LOOP API base URL: {self._settings.loop_api_base_url}",
        }

        checks["environment"] = {
            "status": "PASS",
            "detail": f"Environment: {self._settings.loop_environment.value}",
        }

        checks["webhook_url"] = {
            "status": "PASS" if self._settings.loop_webhook_callback_url else "UNKNOWN",
            "detail": (
                f"Webhook URL configured: {self._settings.loop_webhook_callback_url}"
                if self._settings.loop_webhook_callback_url
                else "LOOP_WEBHOOK_CALLBACK_URL not set — required for async payments"
            ),
        }

        # Try authentication if credentials are configured
        if has_creds:
            try:
                token = await self._adapter._auth.get_token()  # type: ignore[attr-defined]
                checks["authentication"] = {
                    "status": "PASS",
                    "detail": f"Successfully obtained Bearer token (expires_in={token.expires_in}s)",
                }
            except Exception as exc:
                checks["authentication"] = {
                    "status": "FAIL",
                    "detail": f"Failed to obtain token: {exc}",
                }
        else:
            checks["authentication"] = {
                "status": "UNKNOWN",
                "detail": "Cannot test authentication — credentials not configured",
            }

        # Determine overall status
        statuses = [c["status"] for c in checks.values()]
        if all(s == "PASS" for s in statuses):
            overall = "READY"
        elif "FAIL" in statuses:
            overall = "FAILED"
        else:
            overall = "PARTIAL"

        return {
            "overall_status": overall,
            "environment": self._settings.loop_environment.value,
            "checks": checks,
        }

    def list_loop_capabilities(self) -> dict[str, Any]:
        """List all available LOOP API capabilities."""
        from policy.engine import TOOL_RISK_MAP
        return {
            "capabilities": [
                {"tool": tool, "risk": risk.value}
                for tool, risk in TOOL_RISK_MAP.items()
            ],
            "environment": self._settings.loop_environment.value,
            "source": "https://sandbox.loop.co.ke/devportal/docs/loop-api",
        }
