"""
Integration test: verify the documented HMAC test vector against the sandbox.

This test only validates local signing correctness using the documented test
vector from docs/LOOP_API_INVENTORY.md — no network call is made.

For live sandbox API tests run `loop test` which requires valid credentials.
"""
import pytest
from loop.signing import verify_test_vector


def test_documented_test_vector():
    """
    The LOOP docs provide an exact test vector.
    This MUST always pass — if it fails, signing is broken.
    """
    assert verify_test_vector() is True, (
        "HMAC test vector verification failed. "
        "Check loop/signing.py against docs/LOOP_API_INVENTORY.md §'Request Signing'."
    )
