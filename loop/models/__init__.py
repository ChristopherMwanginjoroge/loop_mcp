"""
Pydantic models for LOOP API request and response schemas.

All models are derived strictly from official LOOP API documentation.
No fields are invented or assumed.

Source: https://sandbox.loop.co.ke/devportal/docs/loop-api
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Shared / Base Models
# ---------------------------------------------------------------------------


class LoopResponseEnvelope(BaseModel):
    """
    Common response envelope for all LOOP API responses.

    CRITICAL: The gateway returns HTTP 200 for both successes and handled
    failures. Branch on statusCode in the body, not the HTTP status line.
    Source: All LOOP API OpenAPI specs.
    """

    status_code: int = Field(alias="statusCode")
    message: str = Field(default="")
    data: Any = Field(default=None)

    model_config = {"populate_by_name": True}

    @property
    def is_success(self) -> bool:
        return self.status_code == 200

    @property
    def is_empty_data(self) -> bool:
        """data is {} on non-200 statusCode per LOOP docs."""
        return self.data is None or self.data == {}


class GatewayTimeoutResponse(BaseModel):
    """HTTP 504 response — the one genuine non-200 HTTP response from LOOP gateway."""

    status_code: int = Field(alias="statusCode")
    message: str
    request_id: str = Field(alias="request_id")

    model_config = {"populate_by_name": True}


# ---------------------------------------------------------------------------
# Signing / Security Helpers
# ---------------------------------------------------------------------------


def validate_phone_number(phone: str, field_name: str = "phone") -> str:
    """Validate and normalize a mobile number to 254XXXXXXXXX format."""
    # Remove spaces and leading +
    phone = phone.strip().lstrip("+")

    # Handle 07XXXXXXXX → 2547XXXXXXXX
    if phone.startswith("07") and len(phone) == 10:
        phone = "254" + phone[1:]

    # Handle 7XXXXXXXX → 2547XXXXXXXX
    if phone.startswith("7") and len(phone) == 9:
        phone = "254" + phone

    if not re.match(r"^254\d{9}$", phone):
        raise ValueError(
            f"{field_name} must be a valid Kenyan mobile number "
            f"(07XXXXXXXX, 2547XXXXXXXX, or +2547XXXXXXXX format). Got: {phone!r}"
        )
    return phone


def validate_amount(amount: str, field_name: str = "amount") -> str:
    """Validate that amount is a positive numeric string."""
    try:
        value = Decimal(amount)
    except Exception:
        raise ValueError(f"{field_name} must be a numeric string. Got: {amount!r}")
    if value <= 0:
        raise ValueError(f"{field_name} must be greater than zero. Got: {amount!r}")
    return amount


# ---------------------------------------------------------------------------
# Mpesa Prompt (STK Push) — NEO_MRCHNT_STK
# Source: Mpesa Prompt API v2.0
# ---------------------------------------------------------------------------


class MpesaPromptRequestParameters(BaseModel):
    """
    Parameters for M-Pesa STK Push.
    Signing canonical string: tillNo|timestamp|nonce (pipe-joined)
    """

    till_no: str = Field(alias="tillNo", description="Merchant till. Input to signature.")
    pay_mbl_no: str = Field(alias="payMblNo", description="Customer M-Pesa mobile number")
    amount: str = Field(description="Amount in KES")
    ext_ref_no: str = Field(alias="extRefNo", description="External reference (unique per transaction)")
    callback_url: str = Field(alias="callBackUrl", description="HTTPS URL for async payment outcome")
    timestamp: str = Field(description="ISO-8601 UTC yyyy-MM-ddTHH:mm:ssZ")
    nonce: str = Field(description="UUID v4 lowercase, fresh per request")
    signature: str = Field(description="HMAC-SHA256 hex of 'tillNo|timestamp|nonce'")

    model_config = {"populate_by_name": True}


class MpesaPromptRequest(BaseModel):
    """Full request body for M-Pesa STK Push."""

    service_code: str = Field(
        alias="serviceCode",
        default="NEO_MRCHNT_STK",
        description="Must be NEO_MRCHNT_STK",
    )
    txn_reference: str = Field(alias="txnReference", description="Unique UUID v4 per request")
    request_parameters: MpesaPromptRequestParameters = Field(alias="requestParameters")

    model_config = {"populate_by_name": True}

    @field_validator("service_code")
    @classmethod
    def must_be_neo_mrchnt_stk(cls, v: str) -> str:
        if v != "NEO_MRCHNT_STK":
            raise ValueError("serviceCode must be 'NEO_MRCHNT_STK'")
        return v


class MpesaPromptResponseDetails(BaseModel):
    total_amount: Optional[str] = Field(alias="totalAmount", default=None)
    ref_no: Optional[str] = Field(alias="refNo", default=None)
    rsp_code: Optional[str] = Field(alias="rspCode", default=None)
    order_no: Optional[str] = Field(alias="orderNo", default=None)
    order_token: Optional[str] = Field(alias="orderToken", default=None)
    loop_ref_no: Optional[str] = Field(alias="loopRefNo", default=None)
    server_time: Optional[str] = Field(alias="serverTime", default=None)
    order_date: Optional[str] = Field(alias="orderDate", default=None)
    response_id: Optional[str] = Field(alias="responseId", default=None)

    model_config = {"populate_by_name": True}


class MpesaPromptResponseInner(BaseModel):
    rsp_message: Optional[str] = Field(alias="rspMessage", default=None)
    transaction_ref: Optional[str] = Field(alias="transactionRef", default=None)
    response_details: Optional[MpesaPromptResponseDetails] = Field(
        alias="responseDetails", default=None
    )

    model_config = {"populate_by_name": True}


class MpesaPromptSuccessData(BaseModel):
    service_transaction_status: Optional[str] = Field(
        alias="serviceTransactionStatus", default=None
    )
    request_reference: Optional[str] = Field(alias="requestReference", default=None)
    txn_reference: Optional[str] = Field(alias="txnReference", default=None)
    response: Optional[MpesaPromptResponseInner] = None

    model_config = {"populate_by_name": True}


# ---------------------------------------------------------------------------
# LOOP Prompt (RTP) — NEO_MRCHNT_RTP
# Source: LOOP Prompt API v2 (PROTOTYPED)
# ---------------------------------------------------------------------------


class LoopPromptRequestParameters(BaseModel):
    """
    Parameters for LOOP Request-to-Pay prompt.
    Signing canonical string: merchantTill|timestamp|nonce
    """

    merchant_till: str = Field(alias="merchantTill")
    mobile_no: str = Field(alias="mobileNo", description="Customer LOOP mobile number")
    amount: str = Field(description="Amount as decimal string")
    reason: str = Field(description="Narration shown to customer on prompt")
    callback_url: str = Field(alias="callBackUrl", description="HTTPS URL for completion notification")
    timestamp: str = Field(description="ISO-8601 UTC")
    nonce: str = Field(description="UUID v4 lowercase")
    signature: str = Field(description="HMAC-SHA256 hex of 'merchantTill|timestamp|nonce'")

    model_config = {"populate_by_name": True}


class LoopPromptRequest(BaseModel):
    service_code: str = Field(alias="serviceCode", default="NEO_MRCHNT_RTP")
    txn_reference: str = Field(alias="txnReference")
    request_parameters: LoopPromptRequestParameters = Field(alias="requestParameters")

    model_config = {"populate_by_name": True}

    @field_validator("service_code")
    @classmethod
    def must_be_neo_mrchnt_rtp(cls, v: str) -> str:
        if v != "NEO_MRCHNT_RTP":
            raise ValueError("serviceCode must be 'NEO_MRCHNT_RTP'")
        return v


class LoopPromptPaymentDetails(BaseModel):
    transaction_ref: Optional[str] = Field(alias="transactionRef", default=None)
    rsp_message: Optional[str] = Field(alias="rspMessage", default=None)
    order_no: Optional[str] = Field(alias="orderNo", default=None)
    order_token: Optional[str] = Field(alias="orderToken", default=None)
    order_date: Optional[str] = Field(alias="orderDate", default=None)
    total_amount: Optional[str] = Field(alias="totalAmount", default=None)
    rsp_code: Optional[str] = Field(alias="rspCode", default=None)
    loop_ref_no: Optional[str] = Field(alias="loopRefNo", default=None)
    server_time: Optional[str] = Field(alias="serverTime", default=None)
    response_id: Optional[str] = Field(alias="responseId", default=None)

    model_config = {"populate_by_name": True}


class LoopPromptSuccessData(BaseModel):
    service_transaction_status: Optional[str] = Field(alias="serviceTransactionStatus", default=None)
    request_reference: Optional[str] = Field(alias="requestReference", default=None)
    txn_reference: Optional[str] = Field(alias="txnReference", default=None)
    response: Optional[LoopPromptPaymentDetails] = None

    model_config = {"populate_by_name": True}


class LoopPromptCallbackPayload(BaseModel):
    """
    Completion callback payload from LOOP for LOOP Prompt.

    Note from documentation: "the exact callback field set is still to be
    confirmed by the LOOP integrations team, so treat any fields beyond
    statusCode and txnReference as provisional until confirmed."
    """

    status: Optional[str] = None
    rsp_message: Optional[str] = Field(alias="rspMessage", default=None)
    rsp_code: Optional[str] = Field(alias="rspCode", default=None)
    transaction_ref: Optional[str] = Field(alias="transactionRef", default=None)
    amount: Optional[str] = None
    currency: Optional[str] = None
    result_time: Optional[str] = Field(alias="resultTime", default=None)
    merchant_till: Optional[str] = Field(alias="merchantTill", default=None)
    mobile_no: Optional[str] = Field(alias="mobileNo", default=None)
    reason: Optional[str] = None
    order_no: Optional[str] = Field(alias="orderNo", default=None)
    loop_ref_no: Optional[str] = Field(alias="loopRefNo", default=None)
    response_id: Optional[str] = Field(alias="responseId", default=None)

    model_config = {"populate_by_name": True}


# ---------------------------------------------------------------------------
# Transaction Inquiry — MRCHNT_TXN_INQUIRY
# Source: Merchant Transaction Inquiry API v1.0.0
# ---------------------------------------------------------------------------


class TransactionInquiryRequestParameters(BaseModel):
    """
    IMPORTANT: txnReference here is the ORIGINAL transaction's reference,
    NOT the envelope txnReference for this inquiry call.
    These are two different fields — mixing them up is the most common mistake.
    """

    merchant_till: str = Field(alias="merchantTill")
    txn_reference: str = Field(
        alias="txnReference",
        description="Reference of the ORIGINAL transaction being inquired about",
    )
    timestamp: str
    nonce: str
    signature: str

    model_config = {"populate_by_name": True}


class TransactionInquiryRequest(BaseModel):
    service_code: str = Field(alias="serviceCode", default="MRCHNT_TXN_INQUIRY")
    txn_reference: str = Field(
        alias="txnReference",
        description="Unique reference for THIS inquiry call (not the original transaction)",
    )
    request_parameters: TransactionInquiryRequestParameters = Field(alias="requestParameters")

    model_config = {"populate_by_name": True}

    @field_validator("service_code")
    @classmethod
    def must_be_mrchnt_txn_inquiry(cls, v: str) -> str:
        if v != "MRCHNT_TXN_INQUIRY":
            raise ValueError("serviceCode must be 'MRCHNT_TXN_INQUIRY'")
        return v


class OriginalTransaction(BaseModel):
    txn_reference: Optional[str] = Field(alias="txnReference", default=None)
    transaction_ref: Optional[str] = Field(alias="transactionRef", default=None)
    status: Optional[str] = None
    result_code: Optional[str] = Field(alias="resultCode", default=None)
    result_desc: Optional[str] = Field(alias="resultDesc", default=None)
    final_state: Optional[bool] = Field(alias="finalState", default=None)
    amount: Optional[str] = None
    currency: Optional[str] = None
    till_no: Optional[str] = Field(alias="tillNo", default=None)
    initiated_at: Optional[str] = Field(alias="initiatedAt", default=None)
    last_updated_at: Optional[str] = Field(alias="lastUpdatedAt", default=None)
    retry_count: Optional[int] = Field(alias="retryCount", default=None)

    model_config = {"populate_by_name": True}


class InquiryResult(BaseModel):
    status: Optional[str] = None
    final_state: Optional[bool] = Field(alias="finalState", default=None)
    rsp_message: Optional[str] = Field(alias="rspMessage", default=None)
    result_code: Optional[str] = Field(alias="resultCode", default=None)
    result_desc: Optional[str] = Field(alias="resultDesc", default=None)
    amount: Optional[str] = None
    currency: Optional[str] = None
    till_no: Optional[str] = Field(alias="tillNo", default=None)
    msisdn: Optional[str] = None
    txn_reference: Optional[str] = Field(alias="txnReference", default=None)
    transaction_ref: Optional[str] = Field(alias="transactionRef", default=None)
    original_transaction_ref: Optional[str] = Field(alias="originalTransactionRef", default=None)
    ext_ref_no: Optional[str] = Field(alias="extRefNo", default=None)
    initiated_at: Optional[str] = Field(alias="initiatedAt", default=None)
    last_updated_at: Optional[str] = Field(alias="lastUpdatedAt", default=None)
    transaction: Optional[OriginalTransaction] = None

    model_config = {"populate_by_name": True}


class InquirySuccessData(BaseModel):
    service_transaction_status: Optional[str] = Field(alias="serviceTransactionStatus", default=None)
    request_reference: Optional[str] = Field(alias="requestReference", default=None)
    txn_reference: Optional[str] = Field(alias="txnReference", default=None)
    response: Optional[InquiryResult] = None

    model_config = {"populate_by_name": True}


# ---------------------------------------------------------------------------
# Transaction History — MRCHNT_TXN_HISTORY
# Source: MerchantTransactionHistory API v1.0.0
# ---------------------------------------------------------------------------


class TransactionHistoryRequestParameters(BaseModel):
    """
    Note: limit is NOT part of the canonical signing string.
    Signing canonical: merchantTill|timestamp|nonce
    """

    merchant_till: str = Field(alias="merchantTill")
    limit: int = Field(description="Max transactions to return. NOT part of signing string.")
    timestamp: str
    nonce: str
    signature: str

    model_config = {"populate_by_name": True}


class TransactionHistoryRequest(BaseModel):
    service_code: str = Field(alias="serviceCode", default="MRCHNT_TXN_HISTORY")
    txn_reference: str = Field(
        alias="txnReference",
        description="Unique reference for this history call (not a transaction reference)",
    )
    request_parameters: TransactionHistoryRequestParameters = Field(alias="requestParameters")

    model_config = {"populate_by_name": True}

    @field_validator("service_code")
    @classmethod
    def must_be_mrchnt_txn_history(cls, v: str) -> str:
        if v != "MRCHNT_TXN_HISTORY":
            raise ValueError("serviceCode must be 'MRCHNT_TXN_HISTORY'")
        return v


class HistoryItem(BaseModel):
    txn_reference: Optional[str] = Field(alias="txnReference", default=None)
    transaction_ref: Optional[str] = Field(alias="transactionRef", default=None)
    status: Optional[str] = None
    result_code: Optional[str] = Field(alias="resultCode", default=None)
    result_desc: Optional[str] = Field(alias="resultDesc", default=None)
    final_state: Optional[bool] = Field(alias="finalState", default=None)
    amount: Optional[str] = None
    currency: Optional[str] = None
    till_no: Optional[str] = Field(alias="tillNo", default=None)
    msisdn: Optional[str] = None
    initiated_at: Optional[str] = Field(alias="initiatedAt", default=None)
    last_updated_at: Optional[str] = Field(alias="lastUpdatedAt", default=None)
    retry_count: Optional[int] = Field(alias="retryCount", default=None)

    model_config = {"populate_by_name": True}


class HistoryResult(BaseModel):
    rsp_message: Optional[str] = Field(alias="rspMessage", default=None)
    count: Optional[int] = None
    limit: Optional[int] = None
    transaction_ref: Optional[str] = Field(alias="transactionRef", default=None)
    till_no: Optional[str] = Field(alias="tillNo", default=None)
    msisdn: Optional[str] = None
    status: Optional[str] = None
    transactions: List[HistoryItem] = Field(default_factory=list)

    model_config = {"populate_by_name": True}


class HistorySuccessData(BaseModel):
    service_transaction_status: Optional[str] = Field(alias="serviceTransactionStatus", default=None)
    request_reference: Optional[str] = Field(alias="requestReference", default=None)
    txn_reference: Optional[str] = Field(alias="txnReference", default=None)
    response: Optional[HistoryResult] = None

    model_config = {"populate_by_name": True}


# ---------------------------------------------------------------------------
# Pay to LOOP Till / M-Pesa Till / Paybill — MRCHNT_PAYMENTS
# Source: Pay to LOOP till, Pay to M-Pesa Till, Pay To Paybill APIs v1.0
# ---------------------------------------------------------------------------


class PaymentRequestParameters(BaseModel):
    """
    Shared parameters for MRCHNT_PAYMENTS service code.
    Signing canonical: merchantTill|timestamp|nonce
    """

    merchant_till: str = Field(alias="merchantTill", description="Source till")
    merchant_rcv_till: str = Field(alias="merchantRcvTill", description="Receiving till/paybill")
    account_number: str = Field(alias="accountNumber", description="Reference for receiving till")
    amount: str = Field(description="Amount in KES")
    channel: str = Field(description="LOOP for all payment variants")
    timestamp: str
    nonce: str
    signature: str

    model_config = {"populate_by_name": True}

    @field_validator("channel")
    @classmethod
    def must_be_loop(cls, v: str) -> str:
        if v != "LOOP":
            raise ValueError("channel must be 'LOOP' for payment APIs")
        return v


class PaymentRequest(BaseModel):
    service_code: str = Field(alias="serviceCode", default="MRCHNT_PAYMENTS")
    txn_reference: str = Field(alias="txnReference")
    request_parameters: PaymentRequestParameters = Field(alias="requestParameters")

    model_config = {"populate_by_name": True}

    @field_validator("service_code")
    @classmethod
    def must_be_mrchnt_payments(cls, v: str) -> str:
        if v != "MRCHNT_PAYMENTS":
            raise ValueError("serviceCode must be 'MRCHNT_PAYMENTS'")
        return v


class PaymentResponseDetails(BaseModel):
    rsp_code: Optional[str] = Field(alias="rspCode", default=None)
    request_id: Optional[str] = Field(alias="requestId", default=None)
    service: Optional[str] = None
    response_id: Optional[str] = Field(alias="responseId", default=None)

    model_config = {"populate_by_name": True}


class PaymentResponseInner(BaseModel):
    rsp_message: Optional[str] = Field(alias="rspMessage", default=None)
    transaction_ref: Optional[str] = Field(alias="transactionRef", default=None)
    response_details: Optional[PaymentResponseDetails] = Field(alias="responseDetails", default=None)

    model_config = {"populate_by_name": True}


class PaymentSuccessData(BaseModel):
    service_transaction_status: Optional[str] = Field(alias="serviceTransactionStatus", default=None)
    request_reference: Optional[str] = Field(alias="requestReference", default=None)
    txn_reference: Optional[str] = Field(alias="txnReference", default=None)
    response: Optional[PaymentResponseInner] = None

    model_config = {"populate_by_name": True}


# ---------------------------------------------------------------------------
# Send Money (LOOP / M-Pesa / PesaLink) — MRCHNT_SENDMONEY
# Source: Send Money - Loop, Send Money - M-Pesa, Send Money Pesalink APIs v1.0
# ---------------------------------------------------------------------------


class SendMoneyChannel(str):
    LOOP = "LOOP"
    MPESA = "MPESA"
    PESALINK = "PESALINK"


class SendMoneyRequestParameters(BaseModel):
    """
    Shared parameters for MRCHNT_SENDMONEY service code.
    Signing canonical: merchantTill|timestamp|nonce
    channel determines the rail: LOOP | MPESA | PESALINK
    """

    channel: str = Field(description="LOOP | MPESA | PESALINK")
    merchant_till: str = Field(alias="merchantTill")
    recipient_mobile_no: str = Field(alias="recipientMobileNo")
    amount: str = Field(description="Amount as decimal string")
    purpose_of_payment: str = Field(alias="purposeOfPayment")
    timestamp: str
    nonce: str
    signature: str

    model_config = {"populate_by_name": True}

    @field_validator("channel")
    @classmethod
    def must_be_valid_channel(cls, v: str) -> str:
        if v not in ("LOOP", "MPESA", "PESALINK"):
            raise ValueError("channel must be LOOP, MPESA, or PESALINK")
        return v


class SendMoneyRequest(BaseModel):
    service_code: str = Field(alias="serviceCode", default="MRCHNT_SENDMONEY")
    txn_reference: str = Field(alias="txnReference")
    request_parameters: SendMoneyRequestParameters = Field(alias="requestParameters")

    # Note: Send Money - Loop uses /services/process-service-request2
    # All others use /services/process-request
    # This is handled in the adapter layer

    model_config = {"populate_by_name": True}

    @field_validator("service_code")
    @classmethod
    def must_be_mrchnt_sendmoney(cls, v: str) -> str:
        if v != "MRCHNT_SENDMONEY":
            raise ValueError("serviceCode must be 'MRCHNT_SENDMONEY'")
        return v


class TransferDetails(BaseModel):
    transaction_ref: Optional[str] = Field(alias="transactionRef", default=None)
    rsp_message: Optional[str] = Field(alias="rspMessage", default=None)
    transfer_status: Optional[str] = Field(alias="transferStatus", default=None)
    transfer_order_id: Optional[str] = Field(alias="transferOrderId", default=None)
    transfer_ref_no: Optional[str] = Field(alias="transferRefNo", default=None)
    rsp_code: Optional[str] = Field(alias="rspCode", default=None)
    request_id: Optional[str] = Field(alias="requestId", default=None)
    response_id: Optional[str] = Field(alias="responseId", default=None)

    model_config = {"populate_by_name": True}


class SendMoneySuccessData(BaseModel):
    service_transaction_status: Optional[str] = Field(alias="serviceTransactionStatus", default=None)
    request_reference: Optional[str] = Field(alias="requestReference", default=None)
    txn_reference: Optional[str] = Field(alias="txnReference", default=None)
    response: Optional[TransferDetails] = None

    model_config = {"populate_by_name": True}
