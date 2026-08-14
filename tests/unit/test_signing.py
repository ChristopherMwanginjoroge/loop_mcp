"""
Unit tests for HMAC-SHA256 request signing.

Tests are derived entirely from the documented LOOP test vector.
No invented values.

Test vector source: docs/LOOP_API_INVENTORY.md §"Request Signing"
"""
import hashlib
import hmac
import pytest

from loop.signing import (
    sign_payload,
    sign_stk_payload,
    generate_timestamp,
    generate_nonce,
    verify_test_vector,
)

# ------------------------------------------------------------------ #
# Documented test vector
# ------------------------------------------------------------------ #
TEST_SECRET = "hyqd7bwMr9Kv-C5PW4n7uF4TiMnMp_hyvyhYYkYlcU8"
TEST_TILL = "133239"
TEST_TIMESTAMP = "2026-07-21T08:47:12Z"
TEST_NONCE = "c2a91b7e-4d05-4f8a-a3c6-9e1f5d7b2a48"
EXPECTED_SIG = "8b48798149f4f71095dabbeea88c116730fb56f18c90970b39d992442f9561c9"


class TestSignPayload:
    def test_standard_canonical(self):
        """sign_payload uses merchantTill|timestamp|nonce."""
        sig = sign_payload(
            secret_key=TEST_SECRET,
            merchant_till=TEST_TILL,
            timestamp=TEST_TIMESTAMP,
            nonce=TEST_NONCE,
        )
        assert sig == EXPECTED_SIG

    def test_stk_canonical(self):
        """sign_stk_payload also uses tillNo|timestamp|nonce — same vector."""
        sig = sign_stk_payload(
            secret_key=TEST_SECRET,
            till_no=TEST_TILL,
            timestamp=TEST_TIMESTAMP,
            nonce=TEST_NONCE,
        )
        assert sig == EXPECTED_SIG

    def test_output_is_lowercase_hex(self):
        sig = sign_payload(TEST_SECRET, TEST_TILL, TEST_TIMESTAMP, TEST_NONCE)
        assert sig == sig.lower()
        assert all(c in "0123456789abcdef" for c in sig)
        assert len(sig) == 64  # SHA-256 = 32 bytes = 64 hex chars

    def test_different_nonce_produces_different_sig(self):
        sig1 = sign_payload(TEST_SECRET, TEST_TILL, TEST_TIMESTAMP, TEST_NONCE)
        sig2 = sign_payload(TEST_SECRET, TEST_TILL, TEST_TIMESTAMP, "different-nonce")
        assert sig1 != sig2

    def test_different_till_produces_different_sig(self):
        sig1 = sign_payload(TEST_SECRET, "133238", TEST_TIMESTAMP, TEST_NONCE)
        sig2 = sign_payload(TEST_SECRET, "133239", TEST_TIMESTAMP, TEST_NONCE)
        assert sig1 != sig2

    def test_different_secret_produces_different_sig(self):
        sig1 = sign_payload("wrong-secret", TEST_TILL, TEST_TIMESTAMP, TEST_NONCE)
        sig2 = sign_payload(TEST_SECRET, TEST_TILL, TEST_TIMESTAMP, TEST_NONCE)
        assert sig1 != sig2

    def test_empty_secret_produces_wrong_signature(self):
        # An empty secret key does not raise but produces a different (wrong) signature.
        sig = sign_payload("", TEST_TILL, TEST_TIMESTAMP, TEST_NONCE)
        assert sig != EXPECTED_SIG


class TestGenerateTimestamp:
    def test_iso8601_utc_format(self):
        ts = generate_timestamp()
        import re
        assert re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", ts)

    def test_ends_with_Z(self):
        assert generate_timestamp().endswith("Z")


class TestGenerateNonce:
    def test_is_uuid_format(self):
        import uuid
        n = generate_nonce()
        uuid.UUID(n)  # raises if invalid

    def test_is_lowercase(self):
        n = generate_nonce()
        assert n == n.lower()

    def test_unique_per_call(self):
        nonces = {generate_nonce() for _ in range(100)}
        assert len(nonces) == 100


class TestVerifyTestVector:
    def test_passes(self):
        assert verify_test_vector() is True
