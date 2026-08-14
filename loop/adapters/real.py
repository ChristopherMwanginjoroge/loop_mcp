"""
LOOP Production Adapter placeholder.

[LOOP INFORMATION REQUIRED]
Production API base URL is not documented in the sandbox developer portal.
Obtain from the LOOP Merchant Portal at merchant onboarding.

This module exists as a placeholder. Do not use until:
1. Production API base URL is confirmed
2. Production credentials are obtained from Merchant Portal
3. Production has been approved by LOOP
"""
from __future__ import annotations

from loop.adapters.sandbox import SANDBOX_BASE_URL, SandboxLoopAdapter
from loop.auth.base import BaseAuth

# [LOOP INFORMATION REQUIRED]: Production API base URL
PRODUCTION_BASE_URL = "[LOOP INFORMATION REQUIRED: Production API base URL]"


class ProductionLoopAdapter(SandboxLoopAdapter):
    """
    Adapter for LOOP production API.

    Uses the same endpoint structure as sandbox — only the base URL differs.
    Production credentials must be obtained from the Merchant Portal.

    [LOOP INFORMATION REQUIRED]:
    - Production API base URL
    - Whether any API paths differ in production
    - Production merchant till and secret key
    """

    def __init__(
        self,
        auth: BaseAuth,
        merchant_till: str,
        till_secret_key: str,
    ) -> None:
        if "INFORMATION REQUIRED" in PRODUCTION_BASE_URL:
            raise NotImplementedError(
                "[LOOP INFORMATION REQUIRED] Production API base URL not yet confirmed. "
                "Obtain from the LOOP Merchant Portal at onboarding. "
                "Do not use production mode until this is resolved."
            )
        super().__init__(
            auth=auth,
            merchant_till=merchant_till,
            till_secret_key=till_secret_key,
            base_url=PRODUCTION_BASE_URL,
        )
