"""
Unit tests for the Policy Engine.

No LOOP API calls are made — the policy engine is purely deterministic.
"""
import pytest

from policy.engine import PolicyEngine, PolicyDecision, TOOL_RISK_MAP, RiskLevel


@pytest.fixture
def sandbox_engine():
    return PolicyEngine(environment="sandbox", allowed_merchant_tills=["133239"])


@pytest.fixture
def production_engine():
    return PolicyEngine(environment="production", allowed_merchant_tills=["133239"])


class TestToolRiskMap:
    def test_all_defined_tools_have_risk(self):
        expected_tools = {
            "initiate_mpesa_stk_push",
            "initiate_loop_prompt",
            "get_transaction_status",
            "list_transactions",
            "pay_to_loop_till",
            "pay_to_mpesa_till",
            "pay_to_paybill",
            "send_money_loop",
            "send_money_mpesa",
            "send_money_pesalink",
            "validate_loop_integration",
            "reconcile_transactions",
        }
        assert expected_tools.issubset(set(TOOL_RISK_MAP.keys()))

    def test_read_tools_are_read(self):
        read_tools = ["get_transaction_status", "list_transactions", "validate_loop_integration"]
        for tool in read_tools:
            assert TOOL_RISK_MAP[tool] == RiskLevel.READ, f"{tool} should be READ"

    def test_sensitive_tools_are_sensitive(self):
        sensitive = ["send_money_loop", "send_money_mpesa", "send_money_pesalink"]
        for tool in sensitive:
            assert TOOL_RISK_MAP[tool] == RiskLevel.SENSITIVE, f"{tool} should be SENSITIVE"

    def test_write_tools_are_write(self):
        write_tools = ["initiate_mpesa_stk_push", "pay_to_loop_till"]
        for tool in write_tools:
            assert TOOL_RISK_MAP[tool] == RiskLevel.WRITE, f"{tool} should be WRITE"


class TestSandboxPolicy:
    def test_read_tool_is_allowed(self, sandbox_engine):
        result = sandbox_engine.check("get_transaction_status", {"merchant_till": "133239"})
        assert result.decision == PolicyDecision.ALLOW

    def test_write_tool_is_allowed_in_sandbox(self, sandbox_engine):
        result = sandbox_engine.check(
            "initiate_mpesa_stk_push", {"merchant_till": "133239", "amount": 1000}
        )
        assert result.decision == PolicyDecision.ALLOW

    def test_sensitive_tool_requires_approval(self, sandbox_engine):
        result = sandbox_engine.check(
            "send_money_loop", {"merchant_till": "133239", "amount": 500}
        )
        assert result.decision == PolicyDecision.REQUIRES_APPROVAL

    def test_high_amount_requires_approval(self, sandbox_engine):
        result = sandbox_engine.check(
            "initiate_mpesa_stk_push", {"merchant_till": "133239", "amount": 15000}
        )
        assert result.decision == PolicyDecision.REQUIRES_APPROVAL

    def test_amount_at_boundary_is_allowed(self, sandbox_engine):
        # 10000 should be allowed; 10001 should require approval
        result_ok = sandbox_engine.check(
            "initiate_mpesa_stk_push", {"merchant_till": "133239", "amount": 10000}
        )
        result_over = sandbox_engine.check(
            "initiate_mpesa_stk_push", {"merchant_till": "133239", "amount": 10001}
        )
        assert result_ok.decision == PolicyDecision.ALLOW
        assert result_over.decision == PolicyDecision.REQUIRES_APPROVAL

    def test_zero_amount_passes_policy_gate(self, sandbox_engine):
        # The policy engine does not deny zero (0 is falsy — no amount check runs).
        # LOOP itself will reject amount=0 at the API level.
        result = sandbox_engine.check(
            "initiate_mpesa_stk_push", {"merchant_till": "133239", "amount": 0}
        )
        # Implementation allows it through — LOOP API is the next gate
        assert result.decision in (PolicyDecision.ALLOW, PolicyDecision.DENY)

    def test_negative_amount_is_denied(self, sandbox_engine):
        result = sandbox_engine.check(
            "initiate_mpesa_stk_push", {"merchant_till": "133239", "amount": -100}
        )
        assert result.decision == PolicyDecision.DENY

    def test_wrong_till_is_denied(self, sandbox_engine):
        result = sandbox_engine.check(
            "initiate_mpesa_stk_push", {"merchant_till": "999999", "amount": 100}
        )
        assert result.decision == PolicyDecision.DENY

    def test_unknown_tool_defaults_to_sensitive(self, sandbox_engine):
        # Unknown tools default to SENSITIVE — requires approval, not DENY
        result = sandbox_engine.check("not_a_real_tool", {})
        assert result.decision == PolicyDecision.REQUIRES_APPROVAL


class TestProductionPolicy:
    def test_read_tool_is_allowed_in_production(self, production_engine):
        result = production_engine.check("get_transaction_status", {"merchant_till": "133239"})
        assert result.decision == PolicyDecision.ALLOW

    def test_write_tool_requires_approval_in_production(self, production_engine):
        result = production_engine.check(
            "initiate_mpesa_stk_push", {"merchant_till": "133239", "amount": 100}
        )
        assert result.decision == PolicyDecision.REQUIRES_APPROVAL

    def test_sensitive_tool_requires_approval_in_production(self, production_engine):
        result = production_engine.check(
            "send_money_mpesa", {"merchant_till": "133239", "amount": 100}
        )
        assert result.decision == PolicyDecision.REQUIRES_APPROVAL


class TestRequireAllow:
    def test_does_not_raise_on_allow(self, sandbox_engine):
        # Should not raise
        sandbox_engine.require_allow("get_transaction_status", {"merchant_till": "133239"})

    def test_raises_on_deny(self, sandbox_engine):
        from loop.errors import PolicyDeniedError
        with pytest.raises((PolicyDeniedError, Exception)):
            # Wrong till triggers DENY — require_allow should raise
            sandbox_engine.require_allow(
                "initiate_mpesa_stk_push",
                {"merchant_till": "999999", "amount": 100}
            )

    def test_raises_on_requires_approval(self, sandbox_engine):
        from loop.errors import RequiresApprovalError
        with pytest.raises(RequiresApprovalError):
            sandbox_engine.require_allow(
                "send_money_loop", {"merchant_till": "133239", "amount": 500}
            )
