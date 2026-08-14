"""
Structured error types for the LOOP Developer Agent.

Error codes are derived from official LOOP API documentation.
Internal error codes are prefixed to distinguish from LOOP-issued codes.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional


class LoopErrorCode(str, Enum):
    # Authentication / Authorization
    AUTHENTICATION_ERROR = "AUTHENTICATION_ERROR"
    AUTHORIZATION_ERROR = "AUTHORIZATION_ERROR"
    TOKEN_EXPIRED = "TOKEN_EXPIRED"
    INVALID_SIGNATURE = "INVALID_SIGNATURE"

    # Validation
    VALIDATION_ERROR = "VALIDATION_ERROR"
    INVALID_REQUEST = "INVALID_REQUEST"
    MISSING_REQUIRED_FIELD = "MISSING_REQUIRED_FIELD"
    INVALID_AMOUNT = "INVALID_AMOUNT"
    INVALID_PHONE_NUMBER = "INVALID_PHONE_NUMBER"

    # Payment / Transaction (from documented LOOP statusCodes)
    PAYMENT_FAILED = "PAYMENT_FAILED"
    PAYMENT_PENDING = "PAYMENT_PENDING"
    DUPLICATE_REFERENCE = "DUPLICATE_REFERENCE"   # statusCode 404 in LOOP docs
    PROMPT_DELIVERY_FAILED = "PROMPT_DELIVERY_FAILED"  # statusCode 503

    # Infrastructure
    TIMEOUT = "TIMEOUT"
    RATE_LIMITED = "RATE_LIMITED"
    LOOP_API_ERROR = "LOOP_API_ERROR"
    GATEWAY_TIMEOUT = "GATEWAY_TIMEOUT"  # HTTP 504

    # Reconciliation (local)
    RECONCILIATION_MISMATCH = "RECONCILIATION_MISMATCH"

    # Configuration
    CONFIGURATION_ERROR = "CONFIGURATION_ERROR"
    CREDENTIALS_NOT_CONFIGURED = "CREDENTIALS_NOT_CONFIGURED"

    # Policy
    POLICY_DENIED = "POLICY_DENIED"
    REQUIRES_APPROVAL = "REQUIRES_APPROVAL"

    # Agent
    UNKNOWN_CAPABILITY = "UNKNOWN_CAPABILITY"
    FABRICATION_PREVENTED = "FABRICATION_PREVENTED"


class LoopError(Exception):
    """Base exception for all LOOP Developer Agent errors."""

    def __init__(
        self,
        code: LoopErrorCode,
        message: str,
        loop_status_code: Optional[int] = None,
        loop_message: Optional[str] = None,
        detail: Optional[Any] = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.loop_status_code = loop_status_code
        self.loop_message = loop_message
        self.detail = detail
        self.retryable = retryable

    def to_dict(self) -> dict:
        return {
            "code": self.code.value,
            "message": self.message,
            "loop_status_code": self.loop_status_code,
            "loop_message": self.loop_message,
            "retryable": self.retryable,
        }


class AuthenticationError(LoopError):
    def __init__(self, message: str = "Authentication failed", **kwargs: Any) -> None:
        super().__init__(LoopErrorCode.AUTHENTICATION_ERROR, message, **kwargs)


class AuthorizationError(LoopError):
    def __init__(self, message: str = "Authorization failed", **kwargs: Any) -> None:
        super().__init__(LoopErrorCode.AUTHORIZATION_ERROR, message, **kwargs)


class ValidationError(LoopError):
    def __init__(self, message: str, **kwargs: Any) -> None:
        super().__init__(LoopErrorCode.VALIDATION_ERROR, message, **kwargs)


class DuplicateReferenceError(LoopError):
    """Raised when txnReference has already been used (LOOP statusCode 404)."""

    def __init__(self, reference: str, **kwargs: Any) -> None:
        super().__init__(
            LoopErrorCode.DUPLICATE_REFERENCE,
            f"Transaction reference already used: {reference}",
            loop_status_code=404,
            retryable=False,  # Must use a new reference
            **kwargs,
        )
        self.reference = reference


class PaymentFailedError(LoopError):
    def __init__(self, message: str, **kwargs: Any) -> None:
        super().__init__(LoopErrorCode.PAYMENT_FAILED, message, retryable=False, **kwargs)


class GatewayTimeoutError(LoopError):
    """HTTP 504 from LOOP gateway — safe to retry read operations with fresh params."""

    def __init__(self, request_id: Optional[str] = None, **kwargs: Any) -> None:
        super().__init__(
            LoopErrorCode.GATEWAY_TIMEOUT,
            "LOOP gateway timeout",
            loop_status_code=504,
            retryable=True,
            **kwargs,
        )
        self.request_id = request_id


class PromptDeliveryError(LoopError):
    """Payment prompt could not be delivered (LOOP statusCode 503)."""

    def __init__(self, message: str = "Prompt could not be delivered", **kwargs: Any) -> None:
        super().__init__(
            LoopErrorCode.PROMPT_DELIVERY_FAILED,
            message,
            loop_status_code=503,
            retryable=True,
            **kwargs,
        )


class ConfigurationError(LoopError):
    def __init__(self, message: str, **kwargs: Any) -> None:
        super().__init__(LoopErrorCode.CONFIGURATION_ERROR, message, retryable=False, **kwargs)


class PolicyDeniedError(LoopError):
    def __init__(self, message: str, **kwargs: Any) -> None:
        super().__init__(LoopErrorCode.POLICY_DENIED, message, retryable=False, **kwargs)


class RequiresApprovalError(LoopError):
    """Operation requires explicit human approval before proceeding."""

    def __init__(self, operation: str, details: Optional[dict] = None, **kwargs: Any) -> None:
        super().__init__(
            LoopErrorCode.REQUIRES_APPROVAL,
            f"Operation '{operation}' requires explicit human approval",
            retryable=False,
            **kwargs,
        )
        self.operation = operation
        self.approval_details = details or {}


class ReconciliationMismatchError(LoopError):
    def __init__(
        self,
        reference: str,
        expected_amount: str,
        actual_amount: str,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            LoopErrorCode.RECONCILIATION_MISMATCH,
            f"Reconciliation mismatch for {reference}: expected {expected_amount}, actual {actual_amount}",
            **kwargs,
        )
        self.reference = reference
        self.expected_amount = expected_amount
        self.actual_amount = actual_amount


def map_loop_status_code(
    status_code: int,
    message: str,
    context: str = "",
) -> LoopError:
    """
    Map a LOOP API statusCode (from response body) to a structured LoopError.

    LOOP returns HTTP 200 for most outcomes — the real code is in the body.
    Source: LOOP API documentation statusCode tables.
    """
    if status_code == 200:
        raise ValueError("Status 200 is success — should not be mapped to error")

    if status_code == 400:
        return ValidationError(
            f"Invalid request{': ' + context if context else ''}: {message}",
            loop_status_code=400,
            loop_message=message,
        )
    if status_code == 401:
        return AuthenticationError(
            f"Unauthorized{': ' + context if context else ''}: {message}",
            loop_status_code=401,
            loop_message=message,
        )
    if status_code == 404:
        # In LOOP, 404 in the body = duplicate txnReference
        return DuplicateReferenceError(
            reference=context,
            loop_message=message,
        )
    if status_code == 503:
        return PromptDeliveryError(
            message=message,
            loop_status_code=503,
        )
    if status_code == 504:
        return GatewayTimeoutError(loop_message=message)

    return LoopError(
        code=LoopErrorCode.LOOP_API_ERROR,
        message=f"LOOP API error (statusCode={status_code}): {message}",
        loop_status_code=status_code,
        loop_message=message,
    )
