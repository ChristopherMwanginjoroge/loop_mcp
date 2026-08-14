"""
LOOP Payment Client for the Django demo shop.

Implements M-Pesa STK Push (Mpesa Prompt API) using the documented LOOP API.

Authentication: OAuth2 Client Credentials
Signing:        HMAC-SHA256 — canonical = tillNo|timestamp|nonce (lowercase hex)
Endpoint:       POST /mpesa/1.0/mpesa-prompt

All credentials are loaded from Django settings, which reads from environment.
Nothing is hardcoded.

See: docs/LOOP_API_INVENTORY.md §"Mpesa Prompt API"
"""
import hashlib
import hmac
import json
import logging
import time
import uuid
from base64 import b64encode
from datetime import datetime, timezone
from typing import Optional

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)


class LoopAuthError(Exception):
    """Raised when OAuth2 token acquisition fails."""


class LoopPaymentError(Exception):
    """Raised when LOOP returns a non-200 statusCode in the response body."""

    def __init__(self, status_code: str, message: str):
        self.loop_status_code = status_code
        self.loop_message = message
        super().__init__(f"[{status_code}] {message}")


class LoopClient:
    """
    Synchronous LOOP HTTP client for use inside Django views.

    Implements:
    - OAuth2 Client Credentials token fetch (cached for token lifetime)
    - HMAC-SHA256 request signing per LOOP docs
    - M-Pesa STK Push prompt
    - Transaction status inquiry
    """

    _token: Optional[str] = None
    _token_expires_at: float = 0.0

    def __init__(self):
        self._validate_config()
        self.base_url = settings.LOOP_API_BASE_URL.rstrip("/")
        self.auth_url = settings.LOOP_AUTH_URL
        self.merchant_till = settings.LOOP_MERCHANT_TILL
        self.secret_key = settings.LOOP_TILL_SECRET_KEY
        self.consumer_key = settings.LOOP_CONSUMER_KEY
        self.consumer_secret = settings.LOOP_CONSUMER_SECRET
        self.callback_url = settings.LOOP_WEBHOOK_CALLBACK_URL

    def _validate_config(self):
        required = [
            "LOOP_CONSUMER_KEY",
            "LOOP_CONSUMER_SECRET",
            "LOOP_MERCHANT_TILL",
            "LOOP_TILL_SECRET_KEY",
        ]
        missing = [k for k in required if not getattr(settings, k, "")]
        if missing:
            raise LoopAuthError(
                f"Missing required LOOP settings: {', '.join(missing)}. "
                "See docs/HUMAN_INPUT_REQUIRED.md."
            )

    # ------------------------------------------------------------------ #
    # Authentication
    # ------------------------------------------------------------------ #

    def _get_access_token(self) -> str:
        """Return a valid Bearer token, fetching a new one only when expired."""
        now = time.monotonic()
        if self._token and now < LoopClient._token_expires_at:
            return self._token

        credentials = b64encode(
            f"{self.consumer_key}:{self.consumer_secret}".encode()
        ).decode()

        with httpx.Client(timeout=30) as client:
            resp = client.post(
                self.auth_url,
                headers={
                    "Authorization": f"Basic {credentials}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                data={"grant_type": "client_credentials"},
            )

        if resp.status_code != 200:
            raise LoopAuthError(
                f"Token fetch failed: HTTP {resp.status_code}"
            )

        body = resp.json()
        token = body.get("access_token")
        expires_in = int(body.get("expires_in", 3600))

        if not token:
            raise LoopAuthError("Token response missing access_token field.")

        # Cache with a 60-second buffer before actual expiry
        LoopClient._token = token
        LoopClient._token_expires_at = now + expires_in - 60
        return token

    # ------------------------------------------------------------------ #
    # Request signing
    # ------------------------------------------------------------------ #

    def _sign(self, till_no: str, timestamp: str, nonce: str) -> str:
        """
        Produce HMAC-SHA256 signature for Mpesa Prompt requests.

        Canonical string: tillNo|timestamp|nonce  (pipe-separated, no spaces)
        Output: lowercase hex digest (NOT Base64)

        See docs/LOOP_API_INVENTORY.md §"Request Signing"
        """
        canonical = f"{till_no}|{timestamp}|{nonce}"
        signature = hmac.new(
            self.secret_key.encode(),
            canonical.encode(),
            hashlib.sha256,
        ).hexdigest()
        return signature

    @staticmethod
    def _timestamp() -> str:
        """Return ISO-8601 UTC timestamp at second precision: yyyy-MM-ddTHH:mm:ssZ."""
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    @staticmethod
    def _nonce() -> str:
        """Return a fresh UUID v4 in lowercase."""
        return str(uuid.uuid4())

    # ------------------------------------------------------------------ #
    # API calls
    # ------------------------------------------------------------------ #

    def initiate_stk_push(
        self,
        customer_phone: str,
        amount: int,
        merchant_reference: str,
        description: str = "Payment",
    ) -> dict:
        """
        Send an M-Pesa STK Push prompt to the customer's phone.

        Args:
            customer_phone: Safaricom number in format 2547XXXXXXXX
            amount:         Amount in KES (integer)
            merchant_reference: Unique reference for idempotency (e.g., str(order.reference))
            description:    Short description shown on the M-Pesa prompt

        Returns:
            LOOP response data dict on success (statusCode "200").

        Raises:
            LoopPaymentError: if LOOP returns a non-200 statusCode in the body.

        Endpoint: POST /mpesa/1.0/mpesa-prompt
        See:      docs/LOOP_API_INVENTORY.md §"Mpesa Prompt API"
        """
        token = self._get_access_token()
        timestamp = self._timestamp()
        nonce = self._nonce()
        signature = self._sign(self.merchant_till, timestamp, nonce)

        payload = {
            "tillNo": self.merchant_till,
            "customerPhoneNumber": customer_phone,
            "amount": amount,
            "merchantReference": merchant_reference,
            "description": description,
            "callBackURL": self.callback_url,
            "timestamp": timestamp,
            "nonce": nonce,
            "signature": signature,
        }

        logger.info(
            "Initiating STK push",
            extra={
                "merchant_till": self.merchant_till,
                "customer_phone": customer_phone,
                "amount": amount,
                "merchant_reference": merchant_reference,
            },
        )

        with httpx.Client(timeout=60) as client:
            resp = client.post(
                f"{self.base_url}/mpesa/1.0/mpesa-prompt",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )

        # LOOP always returns HTTP 200 for both success and error.
        # Branch on body statusCode, not HTTP status.
        if resp.status_code == 504:
            raise LoopPaymentError("504", "Gateway timeout — request may still be processing.")

        body = resp.json()
        status_code = str(body.get("statusCode", ""))
        message = body.get("message", "Unknown error")

        if status_code != "200":
            logger.warning(
                "STK push failed",
                extra={"loop_status_code": status_code, "loop_message": message},
            )
            raise LoopPaymentError(status_code, message)

        return body.get("data", {})

    def get_transaction_status(self, merchant_reference: str) -> dict:
        """
        Query the status of a previously initiated transaction.

        Endpoint: POST /collections/1.0/transaction-status
        See:      docs/LOOP_API_INVENTORY.md §"Transaction Inquiry API"
        """
        token = self._get_access_token()
        timestamp = self._timestamp()
        nonce = self._nonce()
        canonical = f"{self.merchant_till}|{timestamp}|{nonce}"
        signature = hmac.new(
            self.secret_key.encode(),
            canonical.encode(),
            hashlib.sha256,
        ).hexdigest()

        payload = {
            "merchantTill": self.merchant_till,
            "merchantReference": merchant_reference,
            "timestamp": timestamp,
            "nonce": nonce,
            "signature": signature,
        }

        with httpx.Client(timeout=30) as client:
            resp = client.post(
                f"{self.base_url}/collections/1.0/transaction-status",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )

        if resp.status_code == 504:
            raise LoopPaymentError("504", "Gateway timeout.")

        body = resp.json()
        status_code = str(body.get("statusCode", ""))
        message = body.get("message", "Unknown error")

        if status_code != "200":
            raise LoopPaymentError(status_code, message)

        return body.get("data", {})
