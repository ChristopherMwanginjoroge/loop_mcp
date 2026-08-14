"""
Policy Engine — Deterministic authorization for LOOP financial operations.

The LLM agent can PROPOSE. The policy engine AUTHORIZES.
The agent CANNOT bypass the policy engine.

Policy decisions:
  ALLOW            — Operation is permitted, proceed
  DENY             — Operation is not permitted, stop
  REQUIRES_APPROVAL — Must obtain explicit human confirmation before proceeding

Risk levels (from docs/MCP_CAPABILITY_MAP.md):
  READ      — Read-only, no financial state change → ALLOW
  WRITE     — Creates/modifies financial state → Policy check
  SENSITIVE — Direct money movement → REQUIRES_APPROVAL
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any, Optional

logger = logging.getLogger(__name__)


class PolicyDecision(str, Enum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    REQUIRES_APPROVAL = "REQUIRES_APPROVAL"


class RiskLevel(str, Enum):
    READ = "READ"
    WRITE = "WRITE"
    SENSITIVE = "SENSITIVE"


@dataclass
class PolicyResult:
    decision: PolicyDecision
    reason: str
    operation: str
    risk_level: RiskLevel
    checks_passed: list[str] = field(default_factory=list)
    checks_failed: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_allowed(self) -> bool:
        return self.decision == PolicyDecision.ALLOW

    @property
    def requires_approval(self) -> bool:
        return self.decision == PolicyDecision.REQUIRES_APPROVAL

    @property
    def is_denied(self) -> bool:
        return self.decision == PolicyDecision.DENY


# Tool risk classifications (from docs/MCP_CAPABILITY_MAP.md)
TOOL_RISK_MAP: dict[str, RiskLevel] = {
    # READ — always ALLOW
    "get_transaction_status": RiskLevel.READ,
    "list_transactions": RiskLevel.READ,
    "validate_loop_integration": RiskLevel.READ,
    "list_loop_capabilities": RiskLevel.READ,
    "get_loop_api_info": RiskLevel.READ,
    "reconcile_transactions": RiskLevel.READ,
    # WRITE — policy check, sandbox auto-approved
    "initiate_mpesa_stk_push": RiskLevel.WRITE,
    "initiate_loop_prompt": RiskLevel.WRITE,
    "pay_to_loop_till": RiskLevel.WRITE,
    "pay_to_mpesa_till": RiskLevel.WRITE,
    "pay_to_paybill": RiskLevel.WRITE,
    # SENSITIVE — always REQUIRES_APPROVAL
    "send_money_loop": RiskLevel.SENSITIVE,
    "send_money_mpesa": RiskLevel.SENSITIVE,
    "send_money_pesalink": RiskLevel.SENSITIVE,
}


class PolicyEngine:
    """
    Deterministic policy engine for LOOP financial operations.

    This is NOT an LLM — decisions are made by deterministic rules.
    The agent cannot override these checks.
    """

    def __init__(
        self,
        environment: str = "sandbox",
        max_single_transaction_kes: Decimal = Decimal("100000"),
        require_approval_above_kes: Decimal = Decimal("10000"),
        allowed_merchant_tills: Optional[list[str]] = None,
    ) -> None:
        self._environment = environment
        self._max_single_transaction = max_single_transaction_kes
        self._approval_threshold = require_approval_above_kes
        self._allowed_tills = set(allowed_merchant_tills) if allowed_merchant_tills else None

    def check(
        self,
        tool_name: str,
        params: dict[str, Any],
        authenticated: bool = True,
        human_approved: bool = False,
    ) -> PolicyResult:
        """
        Evaluate a policy check for a tool invocation.

        Args:
            tool_name: The MCP tool being invoked
            params: Tool parameters (amount, phone, etc.)
            authenticated: Whether the caller is authenticated
            human_approved: Whether explicit human approval has been obtained

        Returns:
            PolicyResult with decision and reasoning
        """
        risk_level = TOOL_RISK_MAP.get(tool_name, RiskLevel.SENSITIVE)
        checks_passed = []
        checks_failed = []

        # 1. Authentication check (all tools)
        if not authenticated:
            checks_failed.append("authentication")
            return PolicyResult(
                decision=PolicyDecision.DENY,
                reason="Not authenticated",
                operation=tool_name,
                risk_level=risk_level,
                checks_passed=checks_passed,
                checks_failed=checks_failed,
            )
        checks_passed.append("authentication")

        # 2. READ operations — always allowed
        if risk_level == RiskLevel.READ:
            checks_passed.append("risk_level:READ")
            return PolicyResult(
                decision=PolicyDecision.ALLOW,
                reason="READ operation — no restrictions",
                operation=tool_name,
                risk_level=risk_level,
                checks_passed=checks_passed,
            )

        # 3. Environment check
        if self._environment not in ("sandbox", "production"):
            checks_failed.append("environment")
            return PolicyResult(
                decision=PolicyDecision.DENY,
                reason=f"Unknown environment: {self._environment}",
                operation=tool_name,
                risk_level=risk_level,
                checks_passed=checks_passed,
                checks_failed=checks_failed,
            )
        checks_passed.append(f"environment:{self._environment}")

        # 4. SENSITIVE operations — always require approval
        if risk_level == RiskLevel.SENSITIVE:
            if not human_approved:
                return PolicyResult(
                    decision=PolicyDecision.REQUIRES_APPROVAL,
                    reason=(
                        f"SENSITIVE operation '{tool_name}' requires explicit human approval. "
                        "This will immediately transfer money and cannot be undone."
                    ),
                    operation=tool_name,
                    risk_level=risk_level,
                    checks_passed=checks_passed,
                    metadata={"requires_confirmation": True},
                )
            checks_passed.append("human_approved")

        # 5. Amount validation (for financial operations)
        amount_str = params.get("amount", "")
        if amount_str:
            amount_result = self._check_amount(amount_str)
            if amount_result == "invalid":
                checks_failed.append("amount:invalid")
                return PolicyResult(
                    decision=PolicyDecision.DENY,
                    reason=f"Invalid amount: {amount_str!r}",
                    operation=tool_name,
                    risk_level=risk_level,
                    checks_passed=checks_passed,
                    checks_failed=checks_failed,
                )
            if amount_result == "exceeds_max":
                checks_failed.append("amount:exceeds_max")
                return PolicyResult(
                    decision=PolicyDecision.DENY,
                    reason=(
                        f"Amount {amount_str} exceeds maximum allowed per transaction "
                        f"(KES {self._max_single_transaction})"
                    ),
                    operation=tool_name,
                    risk_level=risk_level,
                    checks_passed=checks_passed,
                    checks_failed=checks_failed,
                )
            if amount_result == "requires_approval" and not human_approved:
                return PolicyResult(
                    decision=PolicyDecision.REQUIRES_APPROVAL,
                    reason=(
                        f"Amount {amount_str} KES exceeds approval threshold "
                        f"(KES {self._approval_threshold}). Explicit approval required."
                    ),
                    operation=tool_name,
                    risk_level=risk_level,
                    checks_passed=checks_passed,
                    metadata={"requires_confirmation": True, "amount": amount_str},
                )
            checks_passed.append(f"amount:{amount_result}")

        # 6. Merchant till validation
        merchant_till = params.get("merchant_till") or params.get("till_no", "")
        if merchant_till and self._allowed_tills is not None:
            if merchant_till not in self._allowed_tills:
                checks_failed.append("merchant_till:not_authorized")
                return PolicyResult(
                    decision=PolicyDecision.DENY,
                    reason=f"Merchant till {merchant_till!r} is not in the authorized list",
                    operation=tool_name,
                    risk_level=risk_level,
                    checks_passed=checks_passed,
                    checks_failed=checks_failed,
                )
            checks_passed.append("merchant_till:authorized")

        # 7. Production guard — write operations require additional confirmation in production
        if self._environment == "production" and risk_level == RiskLevel.WRITE and not human_approved:
            return PolicyResult(
                decision=PolicyDecision.REQUIRES_APPROVAL,
                reason=(
                    f"WRITE operation '{tool_name}' in PRODUCTION environment requires "
                    "explicit human approval."
                ),
                operation=tool_name,
                risk_level=risk_level,
                checks_passed=checks_passed,
                metadata={"requires_confirmation": True, "environment": "production"},
            )

        checks_passed.append("policy:passed")
        logger.info(
            "Policy check ALLOW: operation=%s risk=%s environment=%s",
            tool_name,
            risk_level.value,
            self._environment,
        )

        return PolicyResult(
            decision=PolicyDecision.ALLOW,
            reason="All policy checks passed",
            operation=tool_name,
            risk_level=risk_level,
            checks_passed=checks_passed,
        )

    def _check_amount(self, amount_str: str) -> str:
        """Return 'ok', 'invalid', 'exceeds_max', or 'requires_approval'."""
        try:
            amount = Decimal(str(amount_str))
        except InvalidOperation:
            return "invalid"

        if amount <= 0:
            return "invalid"

        if amount > self._max_single_transaction:
            return "exceeds_max"

        if amount > self._approval_threshold:
            return "requires_approval"

        return "ok"

    def require_allow(
        self,
        tool_name: str,
        params: dict[str, Any],
        authenticated: bool = True,
        human_approved: bool = False,
    ) -> PolicyResult:
        """
        Run policy check and raise if not ALLOW.
        Convenience method for use in tool implementations.
        """
        from loop.errors import PolicyDeniedError, RequiresApprovalError

        result = self.check(tool_name, params, authenticated, human_approved)

        if result.is_denied:
            raise PolicyDeniedError(result.reason)

        if result.requires_approval:
            raise RequiresApprovalError(
                operation=tool_name,
                details={
                    "reason": result.reason,
                    "risk_level": result.risk_level.value,
                    "checks_passed": result.checks_passed,
                    "params_summary": {
                        k: v for k, v in params.items()
                        if k not in ("signature", "nonce", "timestamp", "secret")
                    },
                },
            )

        return result
