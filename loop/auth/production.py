"""
LOOP Production authentication placeholder.

[LOOP INFORMATION REQUIRED]
The production token endpoint URL is not documented in the sandbox developer portal.
Obtain the production API base URL from the LOOP Merchant Portal at onboarding.

This module mirrors SandboxAuth but uses production credentials.
Do not use this module until production credentials and URL are confirmed.
"""
from __future__ import annotations

from loop.auth.sandbox import SandboxAuth

# [LOOP INFORMATION REQUIRED]: Production token endpoint URL
# This will be confirmed by LOOP at merchant onboarding.
PRODUCTION_TOKEN_URL = "[LOOP INFORMATION REQUIRED: Production token endpoint URL]"


class ProductionAuth(SandboxAuth):
    """
    OAuth 2.0 Client Credentials authentication for LOOP production.

    Uses the same mechanism as sandbox — only the endpoint URL differs.
    Production credentials are separate from sandbox credentials.

    [LOOP INFORMATION REQUIRED]:
    - Production token endpoint URL
    - Whether any additional headers or parameters are required for production
    """

    def __init__(self, consumer_key: str, consumer_secret: str) -> None:
        if "INFORMATION REQUIRED" in PRODUCTION_TOKEN_URL:
            raise NotImplementedError(
                "[LOOP INFORMATION REQUIRED] Production token URL not yet confirmed. "
                "Obtain from the LOOP Merchant Portal at onboarding. "
                "Do not use production mode until this is resolved."
            )
        super().__init__(
            consumer_key=consumer_key,
            consumer_secret=consumer_secret,
            token_url=PRODUCTION_TOKEN_URL,
        )
