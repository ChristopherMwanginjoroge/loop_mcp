"""
Developer Agent — AI-powered assistant for integrating LOOP payments.

The agent can:
1. Inspect a developer's project
2. Discover LOOP capabilities via MCP
3. Create an integration plan
4. Generate integration code
5. Run sandbox tests
6. Detect and explain errors
7. Fix implementations
8. Produce integration reports

The agent NEVER:
- Invents LOOP APIs not in the official documentation
- Fabricates credentials
- Claims success without authoritative LOOP confirmation
- Bypasses the policy engine
- Exposes secrets
- Uses production when sandbox is configured

Agent rules (hardcoded — not configurable via prompts):
- LOOP documentation is the source of truth
- Unknown capabilities are marked [LOOP INFORMATION REQUIRED]
- All financial operations go through the policy engine

Supported LLM providers (set AGENT_PROVIDER in .env):
- anthropic  (default) — requires: pip install anthropic
- mistral               — requires: pip install mistralai
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------ #
# Provider-agnostic LLM backend                                        #
# ------------------------------------------------------------------ #

class _LLMBackend:
    """Thin wrapper that normalises Anthropic and Mistral to a single call interface."""

    def __init__(self, provider: str, api_key: str, model: str) -> None:
        self.provider = provider.lower()
        self.model = model

        if self.provider == "anthropic":
            try:
                import anthropic as _anthropic
                self._client = _anthropic.Anthropic(api_key=api_key)
            except ImportError:
                raise ImportError(
                    "anthropic package required. Install with: pip install anthropic"
                )

        elif self.provider == "mistral":
            try:
                from mistralai.client import Mistral as _Mistral
                self._client = _Mistral(api_key=api_key)
            except ImportError:
                raise ImportError(
                    "mistralai package required. Install with: pip install mistralai"
                )

        else:
            raise ValueError(
                f"Unknown AGENT_PROVIDER {provider!r}. "
                "Supported providers: anthropic, mistral"
            )

    def chat(self, system: str, user: str, max_tokens: int = 4096) -> str:
        """Send a chat message and return the text response."""
        if self.provider == "anthropic":
            response = self._client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            return response.content[0].text

        elif self.provider == "mistral":
            response = self._client.chat.complete(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                max_tokens=max_tokens,
            )
            return response.choices[0].message.content


class ProjectInspector:
    """
    Inspects a developer's project to understand its structure.

    Detects: language, framework, package manager, backend, database,
    existing payment integration, environment configuration, tests.

    Initially supports: Django, FastAPI, Node.js, TypeScript.
    """

    FRAMEWORK_INDICATORS = {
        "django": ["manage.py", "settings.py", "urls.py", "wsgi.py", "asgi.py"],
        "fastapi": ["main.py", "app.py"],
        "flask": ["app.py", "application.py"],
        "express": ["package.json", "app.js", "index.js", "server.js"],
        "nextjs": ["next.config.js", "next.config.ts", "pages/", "app/"],
    }

    PACKAGE_MANAGERS = {
        "pip": ["requirements.txt", "setup.py", "pyproject.toml"],
        "poetry": ["pyproject.toml", "poetry.lock"],
        "npm": ["package.json", "package-lock.json"],
        "yarn": ["yarn.lock"],
        "pnpm": ["pnpm-lock.yaml"],
    }

    PAYMENT_INDICATORS = [
        "mpesa", "daraja", "stripe", "paypal", "flutterwave", "paystack",
        "loop", "payment", "checkout", "billing",
    ]

    def __init__(self, project_path: str) -> None:
        self.project_path = Path(project_path)

    def inspect(self) -> dict[str, Any]:
        """
        Inspect the project and return a structured report.
        """
        if not self.project_path.exists():
            return {"error": f"Project path does not exist: {self.project_path}"}

        result: dict[str, Any] = {
            "path": str(self.project_path),
            "framework": self._detect_framework(),
            "language": self._detect_language(),
            "package_manager": self._detect_package_manager(),
            "has_existing_payment": self._detect_existing_payment(),
            "environment_files": self._find_env_files(),
            "test_files": self._find_test_files(),
            "relevant_files": self._find_relevant_files(),
        }
        return result

    def _detect_framework(self) -> Optional[str]:
        for framework, indicators in self.FRAMEWORK_INDICATORS.items():
            for indicator in indicators:
                if (self.project_path / indicator).exists():
                    return framework
                # Search one level deep
                for child in self.project_path.iterdir():
                    if child.is_dir() and (child / indicator).exists():
                        return framework
        return None

    def _detect_language(self) -> str:
        # Check for Python files
        py_files = list(self.project_path.rglob("*.py"))
        ts_files = list(self.project_path.rglob("*.ts"))
        js_files = list(self.project_path.rglob("*.js"))

        if py_files:
            return "python"
        if ts_files:
            return "typescript"
        if js_files:
            return "javascript"
        return "unknown"

    def _detect_package_manager(self) -> Optional[str]:
        for pm, indicators in self.PACKAGE_MANAGERS.items():
            for indicator in indicators:
                if (self.project_path / indicator).exists():
                    return pm
        return None

    def _detect_existing_payment(self) -> bool:
        """Check if there's an existing payment integration."""
        for py_file in list(self.project_path.rglob("*.py"))[:50]:
            try:
                content = py_file.read_text(errors="ignore").lower()
                if any(indicator in content for indicator in self.PAYMENT_INDICATORS):
                    return True
            except Exception:
                pass
        return False

    def _find_env_files(self) -> list[str]:
        env_files = []
        for pattern in [".env", ".env.example", ".env.local", ".env.development"]:
            if (self.project_path / pattern).exists():
                env_files.append(pattern)
        return env_files

    def _find_test_files(self) -> list[str]:
        test_files = []
        for pattern in ["tests/", "test/", "*_test.py", "test_*.py", "*.test.ts"]:
            found = list(self.project_path.rglob(pattern))
            test_files.extend(str(f.relative_to(self.project_path)) for f in found[:10])
        return test_files[:20]

    def _find_relevant_files(self) -> list[str]:
        """Find files relevant to payment integration."""
        relevant = []
        keywords = ["payment", "checkout", "order", "billing", "views", "urls", "models"]
        for py_file in list(self.project_path.rglob("*.py"))[:100]:
            name = py_file.name.lower()
            if any(kw in name for kw in keywords):
                relevant.append(str(py_file.relative_to(self.project_path)))
        return relevant[:20]


class DeveloperAgent:
    """
    AI-powered developer agent for LOOP payment integrations.

    Uses Claude as the LLM for planning and code generation,
    but all LOOP operations go through the MCP server.

    The agent never invents LOOP APIs or fabricates results.
    """

    SYSTEM_PROMPT = """You are the LOOP Developer Agent — an expert AI assistant for integrating LOOP financial APIs.

You have access to LOOP MCP tools that connect to the real LOOP sandbox API.

STRICT RULES (never violate):
1. Never invent LOOP API endpoints, parameters, or behaviors not in official docs
2. Never fabricate credentials or transaction results
3. Never claim payment success without authoritative LOOP confirmation
4. Never bypass the policy engine
5. Never expose secrets (API keys, tokens, secrets)
6. Never use production when sandbox is configured
7. Never silently retry financial write operations
8. Never modify sensitive code without user confirmation
9. Always explain which LOOP API capability you are using
10. For unknown capabilities, say [LOOP INFORMATION REQUIRED]

AVAILABLE LOOP CAPABILITIES (from official docs):
- initiate_mpesa_stk_push: M-Pesa STK Push (collect payment from customer)
- initiate_loop_prompt: LOOP Request-to-Pay (PROTOTYPED)
- get_transaction_status: Look up transaction by reference
- list_transactions: Get transaction history for a till
- pay_to_loop_till: Pay to another LOOP merchant till
- pay_to_mpesa_till: Pay to M-Pesa buy goods till
- pay_to_paybill: Pay to M-Pesa paybill
- send_money_loop: Send to LOOP wallet (SENSITIVE - requires approval)
- send_money_mpesa: Send to M-Pesa account (SENSITIVE - requires approval)
- send_money_pesalink: Send to bank via PesaLink (SENSITIVE - requires approval)
- validate_loop_integration: Health check (loop doctor)
- list_loop_capabilities: Show all available tools

NOT DOCUMENTED (do not implement):
- Balance inquiry: [LOOP INFORMATION REQUIRED]
- Refunds/reversals: [LOOP INFORMATION REQUIRED]
- Settlement: [LOOP INFORMATION REQUIRED]
- Merchant management: [LOOP INFORMATION REQUIRED]

SANDBOX INFORMATION:
- Environment: sandbox
- Base URL: https://sandbox.loop.co.ke/gateway
- Test tills: 133238, 133239, 133240 (from official docs)
- Authentication: OAuth 2.0 Client Credentials

Always be honest about what you can and cannot do.
Always prefer official LOOP documentation over assumptions."""

    def __init__(
        self,
        api_key: str,
        model: str | None = None,
        provider: str = "anthropic",
        # Legacy kwarg kept for backward compatibility
        anthropic_api_key: str | None = None,
    ) -> None:
        # Support old callers that passed anthropic_api_key= explicitly
        if anthropic_api_key and not api_key:
            api_key = anthropic_api_key

        # Default models per provider
        _default_models = {
            "anthropic": "claude-sonnet-4-5",
            "mistral": "mistral-large-latest",
        }
        if model is None:
            model = _default_models.get(provider, "mistral-large-latest")

        self._model = model
        self._provider = provider
        self._llm = _LLMBackend(provider=provider, api_key=api_key, model=model)

    def create_integration_plan(
        self,
        project_info: dict[str, Any],
        user_request: str,
    ) -> str:
        """Create a detailed LOOP integration plan for a project."""
        prompt = f"""
Developer Request: {user_request}

Project Information:
{json.dumps(project_info, indent=2)}

Available LOOP Capabilities:
- M-Pesa STK Push: Collect payment from customer's phone (async, webhook required)
- LOOP Prompt: RTP to LOOP app (PROTOTYPED)  
- Transaction Status: Poll individual transactions
- Transaction History: List recent transactions
- Pay to LOOP Till: Inter-merchant LOOP payments
- Pay to M-Pesa Till: Pay M-Pesa buy goods
- Pay to Paybill: Pay M-Pesa paybill
- Send Money (LOOP/M-Pesa/PesaLink): Payouts (SENSITIVE)

Create a detailed integration plan. For each step:
1. What LOOP API capability will be used
2. What code needs to be written
3. What configuration is needed
4. What tests to run

Important:
- Only use documented LOOP capabilities
- Mark undocumented features as [LOOP INFORMATION REQUIRED]
- Include webhook handling for async operations
- Include error handling
- Include sandbox testing steps
"""
        return self._llm.chat(self.SYSTEM_PROMPT, prompt, max_tokens=4096)

    def generate_django_integration(
        self,
        project_info: dict[str, Any],
        merchant_till: str = "${LOOP_MERCHANT_TILL}",
    ) -> dict[str, str]:
        """
        Generate LOOP integration code for a Django project.

        Returns a dict of {filename: content} for all files to create.
        """
        import anthropic

        prompt = f"""
Generate complete LOOP M-Pesa STK Push integration code for a Django project.

Project info: {json.dumps(project_info, indent=2)}
Merchant Till: {merchant_till}

Generate the following files:
1. loop_integration/client.py — LOOP API client using the documented API
2. loop_integration/views.py — Django views for payment initiation and webhook
3. loop_integration/urls.py — URL patterns
4. loop_integration/models.py — Payment model to track transactions
5. loop_integration/tests.py — Tests for the integration

Use these LOOP API facts (from official docs):
- Token endpoint: POST https://sandbox.loop.co.ke/gateway/auth/1.0/oauth2/token
  - Auth: Basic base64(consumerKey:consumerSecret)
  - Body: grant_type=client_credentials
  - Response: {{access_token, token_type: "Bearer", expires_in: 3600}}

- STK Push: POST https://sandbox.loop.co.ke/gateway/mpesa-prompt/2.0/services/process-request
  - Auth: Bearer token
  - serviceCode: "NEO_MRCHNT_STK"
  - Signing: HMAC-SHA256(tillNo|timestamp|nonce) → lowercase hex
  - Body: {{serviceCode, txnReference, requestParameters: {{tillNo, payMblNo, amount, extRefNo, callBackUrl, timestamp, nonce, signature}}}}
  - Response: HTTP 200 always — branch on body statusCode
  - Async: customer approves via prompt → LOOP POSTs to callBackUrl

- Transaction Inquiry: POST https://sandbox.loop.co.ke/gateway/transaction-inquiry/1.0.0/services/process-request
  - serviceCode: "MRCHNT_TXN_INQUIRY"
  - Signing: HMAC-SHA256(merchantTill|timestamp|nonce)

Rules:
- Load credentials from environment variables only
- Never hardcode secrets
- Include idempotency handling
- Include webhook signature validation placeholder with [LOOP INFORMATION REQUIRED] comment
- Include proper error handling for LOOP statusCodes
- Use Django models to persist payment state
- Include both synchronous response handling AND webhook handling
- Add docstrings explaining which LOOP API is being used

Return each file as a JSON object with filename as key and code as value.
"""
        response = self._llm.chat(self.SYSTEM_PROMPT, prompt, max_tokens=8192)

        # Parse the response into files
        # The agent returns structured code — parse it
        text = response
        return {"agent_output": text}

    def explain_error(self, error: dict[str, Any], context: str = "") -> str:
        """Explain a LOOP API error in developer-friendly terms."""
        prompt = f"""
A LOOP API integration has encountered an error:

Error: {json.dumps(error, indent=2)}
Context: {context}

Explain:
1. What caused this error
2. Which LOOP API is involved (only officially documented)
3. How to fix it
4. How to prevent it in the future

Be specific and reference the official LOOP documentation behavior.
Do not invent error codes or API behaviors not documented.
"""
        return self._llm.chat(self.SYSTEM_PROMPT, prompt, max_tokens=2048)

    def generate_integration_report(
        self,
        project_info: dict[str, Any],
        test_results: list[dict[str, Any]],
        validation_result: dict[str, Any],
    ) -> str:
        """Generate a comprehensive integration report."""
        import anthropic

        prompt = f"""
Generate a comprehensive LOOP integration report.

Project: {json.dumps(project_info, indent=2)}
Validation: {json.dumps(validation_result, indent=2)}
Test Results: {json.dumps(test_results, indent=2)}

Include:
1. Integration summary
2. Which LOOP APIs are integrated
3. Test results (only report what actually ran)
4. Configuration status
5. Known limitations or [LOOP INFORMATION REQUIRED] items
6. Next steps for production readiness

Be honest about what works, what doesn't, and what is unknown.
"""
        return self._llm.chat(self.SYSTEM_PROMPT, prompt, max_tokens=4096)
