"""
HMAC-SHA256 request signing for LOOP APIs.

Signing algorithm sourced from official LOOP documentation.
All APIs use the same signing scheme.

Canonical string formats (from official docs):
- Most APIs:      merchantTill|timestamp|nonce
- Mpesa Prompt:   tillNo|timestamp|nonce

Rules (from official docs):
- Pipe-joined (|), no whitespace
- Output: lowercase hex (NOT Base64, NOT uppercase)
- timestamp: ISO-8601 UTC yyyy-MM-ddTHH:mm:ssZ, second precision
- nonce: UUID v4, lowercase, fresh per request including retries
- Reusing a nonce within the replay window is rejected
- Expired or future timestamps are rejected

Test vector (from official docs):
  secret = "hyqd7bwMr9Kv-C5PW4n7uF4TiMnMp_hyvyhYYkYlcU8"
  till   = "133239"
  ts     = "2026-07-21T08:47:12Z"
  nonce  = "c2a91b7e-4d05-4f8a-a3c6-9e1f5d7b2a48"
  → sig  = "8b48798149f4f71095dabbeea88c116730fb56f18c90970b39d992442f9561c9"
"""
from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import datetime, timezone


def generate_timestamp() -> str:
    """Return current UTC timestamp in LOOP required format: yyyy-MM-ddTHH:mm:ssZ"""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_nonce() -> str:
    """Return a fresh UUID v4 lowercase string — unique per request."""
    return str(uuid.uuid4()).lower()


def sign_payload(
    secret_key: str,
    merchant_till: str,
    timestamp: str,
    nonce: str,
) -> str:
    """
    Compute HMAC-SHA256 signature for LOOP APIs.

    Canonical string: merchantTill|timestamp|nonce (pipe-joined)
    Output: lowercase hex (not Base64)

    This covers all LOOP APIs except Mpesa Prompt (which uses tillNo).
    Use sign_stk_payload() for Mpesa Prompt.
    """
    canonical = f"{merchant_till}|{timestamp}|{nonce}"
    return _hmac_sha256_hex(secret_key, canonical)


def sign_stk_payload(
    secret_key: str,
    till_no: str,
    timestamp: str,
    nonce: str,
) -> str:
    """
    Compute HMAC-SHA256 signature for Mpesa Prompt (STK Push).

    Canonical string: tillNo|timestamp|nonce (pipe-joined)
    Note: Mpesa Prompt uses 'tillNo' (not 'merchantTill') in the canonical string.
    Source: Mpesa Prompt API v2.0 documentation.
    """
    canonical = f"{till_no}|{timestamp}|{nonce}"
    return _hmac_sha256_hex(secret_key, canonical)


def _hmac_sha256_hex(secret_key: str, canonical: str) -> str:
    """Compute HMAC-SHA256 and return lowercase hex string."""
    digest = hmac.new(
        secret_key.encode("utf-8"),
        canonical.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()  # hexdigest() returns lowercase hex — correct format
    return digest


def verify_test_vector() -> bool:
    """
    Verify signing implementation against the test vector from official docs.
    Returns True if implementation is correct.
    """
    expected = "8b48798149f4f71095dabbeea88c116730fb56f18c90970b39d992442f9561c9"
    actual = sign_payload(
        secret_key="hyqd7bwMr9Kv-C5PW4n7uF4TiMnMp_hyvyhYYkYlcU8",
        merchant_till="133239",
        timestamp="2026-07-21T08:47:12Z",
        nonce="c2a91b7e-4d05-4f8a-a3c6-9e1f5d7b2a48",
    )
    return actual == expected
