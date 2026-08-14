"""
LOOP Sandbox authentication — OAuth 2.0 Client Credentials.

Authentication mechanism sourced from official LOOP documentation:
POST https://sandbox.loop.co.ke/gateway/auth/1.0/oauth2/token
Authorization: Basic base64(consumerKey:consumerSecret)
Content-Type: application/x-www-form-urlencoded
Body: grant_type=client_credentials

Source: https://sandbox.loop.co.ke/devportal/docs/loop-api (Authorisation API, v1.0)
"""
from __future__ import annotations

import asyncio
import base64
import logging
from datetime import datetime, timezone
from typing import Optional

import httpx

from loop.auth.base import BaseAuth, TokenResponse
from loop.errors import AuthenticationError, ConfigurationError

logger = logging.getLogger(__name__)

# Official sandbox token endpoint — from LOOP API documentation
SANDBOX_TOKEN_URL = "https://sandbox.loop.co.ke/gateway/auth/1.0/oauth2/token"


class SandboxAuth(BaseAuth):
    """
    OAuth 2.0 Client Credentials authentication for the LOOP sandbox.

    Credentials (consumer_key, consumer_secret) are never logged.
    Token is cached until near-expiry.
    """

    def __init__(
        self,
        consumer_key: str,
        consumer_secret: str,
        token_url: str = SANDBOX_TOKEN_URL,
    ) -> None:
        if not consumer_key or not consumer_secret:
            raise ConfigurationError(
                "LOOP_CONSUMER_KEY and LOOP_CONSUMER_SECRET must be set. "
                "See docs/HUMAN_INPUT_REQUIRED.md"
            )
        self._consumer_key = consumer_key
        self._consumer_secret = consumer_secret
        self._token_url = token_url
        self._cached_token: Optional[TokenResponse] = None
        self._lock = asyncio.Lock()

    def _build_basic_auth_header(self) -> str:
        """
        Build Basic Auth header per LOOP documentation:
        Base64(consumerKey:consumerSecret)
        """
        credentials = f"{self._consumer_key}:{self._consumer_secret}"
        encoded = base64.b64encode(credentials.encode("utf-8")).decode("ascii")
        return f"Basic {encoded}"

    async def _fetch_token(self) -> TokenResponse:
        """
        Fetch a new token from the LOOP token endpoint.
        Credentials are NEVER logged.
        """
        headers = {
            "Authorization": self._build_basic_auth_header(),
            "Content-Type": "application/x-www-form-urlencoded",
        }
        data = {"grant_type": "client_credentials"}

        logger.debug("Requesting LOOP OAuth2 token from %s", self._token_url)

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self._token_url,
                    headers=headers,
                    data=data,
                )
        except httpx.TimeoutException as exc:
            raise AuthenticationError(
                "Timeout while requesting LOOP access token"
            ) from exc
        except httpx.RequestError as exc:
            raise AuthenticationError(
                f"Network error while requesting LOOP access token: {exc}"
            ) from exc

        if response.status_code == 401:
            # Do NOT log credentials in error message
            raise AuthenticationError(
                "LOOP token request failed: invalid Consumer Key or Consumer Secret. "
                "Obtain credentials from Developer Portal → Application → Sandbox Keys.",
                loop_status_code=401,
            )

        if response.status_code == 400:
            try:
                body = response.json()
                error = body.get("error", "unknown")
                desc = body.get("error_description", "")
            except Exception:
                error, desc = "parse_error", response.text[:200]
            raise AuthenticationError(
                f"LOOP token request bad request: {error} — {desc}",
                loop_status_code=400,
            )

        if response.status_code != 200:
            raise AuthenticationError(
                f"Unexpected LOOP token response: HTTP {response.status_code}",
                loop_status_code=response.status_code,
            )

        try:
            body = response.json()
        except Exception as exc:
            raise AuthenticationError(
                "Could not parse LOOP token response as JSON"
            ) from exc

        access_token = body.get("access_token")
        if not access_token:
            raise AuthenticationError(
                "LOOP token response missing 'access_token' field"
            )

        token = TokenResponse(
            access_token=access_token,
            token_type=body.get("token_type", "Bearer"),
            expires_in=int(body.get("expires_in", 3600)),
            refresh_token=body.get("refresh_token"),
        )

        logger.info(
            "LOOP OAuth2 token obtained successfully (expires_in=%d s)",
            token.expires_in,
        )
        return token

    async def get_token(self) -> TokenResponse:
        """Return a valid token, fetching a new one if necessary."""
        async with self._lock:
            if self._cached_token is None or self._cached_token.is_expired():
                self._cached_token = await self._fetch_token()
            return self._cached_token

    async def force_refresh(self) -> TokenResponse:
        """Force-fetch a new token."""
        async with self._lock:
            self._cached_token = await self._fetch_token()
            return self._cached_token
