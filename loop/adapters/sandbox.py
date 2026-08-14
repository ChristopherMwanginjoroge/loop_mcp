"""
LOOP Sandbox API Adapter.

Implements all documented LOOP API operations against the sandbox environment.
All endpoints and parameters sourced from official LOOP documentation.

Sandbox base URL: https://sandbox.loop.co.ke/gateway
Source: https://sandbox.loop.co.ke/devportal/docs/loop-api
"""
from __future__ import annotations

import logging
from typing import Any, Optional

import httpx

from loop.adapters.base import BaseLoopAdapter
from loop.auth.base import BaseAuth
from loop.errors import (
    AuthenticationError,
    GatewayTimeoutError,
    LoopError,
    LoopErrorCode,
    map_loop_status_code,
)
from loop.models import (
    HistorySuccessData,
    InquirySuccessData,
    LoopPromptRequest,
    LoopPromptRequestParameters,
    LoopPromptSuccessData,
    MpesaPromptRequest,
    MpesaPromptRequestParameters,
    MpesaPromptSuccessData,
    PaymentRequest,
    PaymentRequestParameters,
    PaymentSuccessData,
    SendMoneyRequest,
    SendMoneyRequestParameters,
    SendMoneySuccessData,
    TransactionHistoryRequest,
    TransactionHistoryRequestParameters,
    TransactionInquiryRequest,
    TransactionInquiryRequestParameters,
)
from loop.signing import (
    generate_nonce,
    generate_timestamp,
    sign_payload,
    sign_stk_payload,
)

logger = logging.getLogger(__name__)

# Official LOOP sandbox API endpoint base URL
# Source: LOOP API OpenAPI specs — servers[0].url
SANDBOX_BASE_URL = "https://sandbox.loop.co.ke/gateway"

# API paths (from official OpenAPI specs)
API_PATHS = {
    "mpesa_prompt": "/mpesa-prompt/2.0/services/process-request",
    "loop_prompt": "/loop-prompt/2/services/process-request",
    "transaction_inquiry": "/transaction-inquiry/1.0.0/services/process-request",
    "transaction_history": "/transaction-history/1.0.0/services/process-request",
    "pay_to_loop_till": "/pay-to-looptill/1.0/services/process-request",
    "pay_to_mpesa_till": "/pay-to-mpesa-till/1.0/services/process-request",
    "pay_to_paybill": "/pay-to-paybill/1.0/services/process-request",
    "send_money_loop": "/send-money-loop/1.0/services/process-service-request2",
    "send_money_mpesa": "/send-money-mpesa/1.0/services/process-request",
    "send_money_pesalink": "/send-money-pesalink/1.0/services/process-request",
}


class SandboxLoopAdapter(BaseLoopAdapter):
    """
    Adapter for the LOOP sandbox API.

    All HTTP requests go through this adapter.
    MCP tools and services must NOT make HTTP requests directly.
    """

    def __init__(
        self,
        auth: BaseAuth,
        merchant_till: str,
        till_secret_key: str,
        base_url: str = SANDBOX_BASE_URL,
        timeout: float = 30.0,
    ) -> None:
        self._auth = auth
        self._merchant_till = merchant_till
        self._till_secret_key = till_secret_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    async def _get_auth_header(self) -> str:
        """Obtain a valid Bearer token, refreshing if needed."""
        try:
            token = await self._auth.get_token()
            return token.authorization_header
        except Exception as exc:
            raise AuthenticationError(
                f"Failed to obtain LOOP access token: {exc}"
            ) from exc

    async def _post(
        self,
        path_key: str,
        payload: dict,
        operation_name: str,
    ) -> dict:
        """
        POST a signed request to the LOOP API.

        Returns the parsed response body dict.
        Raises LoopError subclasses for all error conditions.
        """
        url = self._base_url + API_PATHS[path_key]
        auth_header = await self._get_auth_header()

        headers = {
            "Authorization": auth_header,
            "Content-Type": "application/json",
        }

        logger.info(
            "LOOP API request: operation=%s url=%s txnReference=%s",
            operation_name,
            url,
            payload.get("txnReference", "?"),
        )

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise GatewayTimeoutError() from exc
        except httpx.RequestError as exc:
            raise LoopError(
                LoopErrorCode.LOOP_API_ERROR,
                f"Network error calling LOOP API ({operation_name}): {exc}",
            ) from exc

        # HTTP 504 is the one genuine non-200 response
        if response.status_code == 504:
            try:
                body = response.json()
                request_id = body.get("request_id")
            except Exception:
                request_id = None
            raise GatewayTimeoutError(request_id=request_id)

        # Token expired mid-session — retry once with fresh token
        if response.status_code == 401:
            logger.info("LOOP returned HTTP 401 — refreshing token and retrying")
            await self._auth.force_refresh()
            auth_header = await self._get_auth_header()
            headers["Authorization"] = auth_header
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.post(url, headers=headers, json=payload)
            except httpx.RequestError as exc:
                raise LoopError(
                    LoopErrorCode.LOOP_API_ERROR,
                    f"Network error on retry ({operation_name}): {exc}",
                ) from exc

        # Parse response body
        try:
            body = response.json()
        except Exception as exc:
            raise LoopError(
                LoopErrorCode.LOOP_API_ERROR,
                f"Could not parse LOOP API response as JSON ({operation_name}): {response.text[:200]}",
            ) from exc

        # LOOP returns HTTP 200 for both success and handled failures
        # The real outcome is in body["statusCode"]
        status_code = body.get("statusCode", response.status_code)
        message = body.get("message", "")

        logger.info(
            "LOOP API response: operation=%s statusCode=%s message=%s",
            operation_name,
            status_code,
            message,
        )

        if status_code != 200:
            raise map_loop_status_code(status_code, message)

        return body

    def _build_signed_params(self, additional: dict) -> dict:
        """Build signing parameters (timestamp, nonce, signature) for standard APIs."""
        timestamp = generate_timestamp()
        nonce = generate_nonce()
        signature = sign_payload(
            secret_key=self._till_secret_key,
            merchant_till=self._merchant_till,
            timestamp=timestamp,
            nonce=nonce,
        )
        return {
            "timestamp": timestamp,
            "nonce": nonce,
            "signature": signature,
            **additional,
        }

    def _build_signed_stk_params(self, till_no: str, additional: dict) -> dict:
        """Build signing parameters for STK Push (uses tillNo not merchantTill)."""
        timestamp = generate_timestamp()
        nonce = generate_nonce()
        signature = sign_stk_payload(
            secret_key=self._till_secret_key,
            till_no=till_no,
            timestamp=timestamp,
            nonce=nonce,
        )
        return {
            "timestamp": timestamp,
            "nonce": nonce,
            "signature": signature,
            **additional,
        }

    # ------------------------------------------------------------------ #
    # COLLECTIONS
    # ------------------------------------------------------------------ #

    async def initiate_mpesa_stk_push(
        self,
        till_no: str,
        customer_phone: str,
        amount: str,
        external_reference: str,
        callback_url: str,
        txn_reference: str,
    ) -> MpesaPromptSuccessData:
        """
        Initiate M-Pesa STK Push.
        Source: Mpesa Prompt API v2.0 — NEO_MRCHNT_STK
        Signing string: tillNo|timestamp|nonce
        """
        params = self._build_signed_stk_params(
            till_no=till_no,
            additional={
                "tillNo": till_no,
                "payMblNo": customer_phone,
                "amount": amount,
                "extRefNo": external_reference,
                "callBackUrl": callback_url,
            },
        )

        payload = {
            "serviceCode": "NEO_MRCHNT_STK",
            "txnReference": txn_reference,
            "requestParameters": params,
        }

        body = await self._post("mpesa_prompt", payload, "initiate_mpesa_stk_push")

        data = body.get("data", {})
        return MpesaPromptSuccessData.model_validate(data)

    async def initiate_loop_prompt(
        self,
        merchant_till: str,
        customer_phone: str,
        amount: str,
        reason: str,
        callback_url: str,
        txn_reference: str,
    ) -> LoopPromptSuccessData:
        """
        Initiate LOOP Request-to-Pay prompt.
        Source: LOOP Prompt API v2 — NEO_MRCHNT_RTP (PROTOTYPED)
        Signing string: merchantTill|timestamp|nonce
        """
        signed = self._build_signed_params({
            "merchantTill": merchant_till,
            "mobileNo": customer_phone,
            "amount": amount,
            "reason": reason,
            "callBackUrl": callback_url,
        })

        payload = {
            "serviceCode": "NEO_MRCHNT_RTP",
            "txnReference": txn_reference,
            "requestParameters": signed,
        }

        body = await self._post("loop_prompt", payload, "initiate_loop_prompt")

        data = body.get("data", {})
        return LoopPromptSuccessData.model_validate(data)

    # ------------------------------------------------------------------ #
    # TRANSACTIONS
    # ------------------------------------------------------------------ #

    async def get_transaction_status(
        self,
        merchant_till: str,
        original_txn_reference: str,
        inquiry_txn_reference: str,
    ) -> InquirySuccessData:
        """
        Look up status of a transaction.
        Source: Merchant Transaction Inquiry API v1.0.0 — MRCHNT_TXN_INQUIRY

        IMPORTANT: Two different txnReference fields:
        - inquiry_txn_reference: identifies THIS inquiry call (outer envelope)
        - original_txn_reference: identifies the ORIGINAL transaction (inside requestParameters)
        """
        signed = self._build_signed_params({
            "merchantTill": merchant_till,
            "txnReference": original_txn_reference,  # The ORIGINAL transaction's reference
        })

        payload = {
            "serviceCode": "MRCHNT_TXN_INQUIRY",
            "txnReference": inquiry_txn_reference,  # Fresh UUID for this inquiry call
            "requestParameters": signed,
        }

        body = await self._post("transaction_inquiry", payload, "get_transaction_status")

        data = body.get("data", {})
        return InquirySuccessData.model_validate(data)

    async def list_transactions(
        self,
        merchant_till: str,
        limit: int,
        txn_reference: str,
    ) -> HistorySuccessData:
        """
        Retrieve transaction history for a merchant till.
        Source: MerchantTransactionHistory API v1.0.0 — MRCHNT_TXN_HISTORY
        Note: limit is NOT part of the signing canonical string.
        """
        timestamp = generate_timestamp()
        nonce = generate_nonce()
        signature = sign_payload(
            secret_key=self._till_secret_key,
            merchant_till=merchant_till,
            timestamp=timestamp,
            nonce=nonce,
        )

        payload = {
            "serviceCode": "MRCHNT_TXN_HISTORY",
            "txnReference": txn_reference,
            "requestParameters": {
                "merchantTill": merchant_till,
                "limit": limit,  # Sent as JSON number, not part of signing string
                "timestamp": timestamp,
                "nonce": nonce,
                "signature": signature,
            },
        }

        body = await self._post("transaction_history", payload, "list_transactions")

        data = body.get("data", {})
        return HistorySuccessData.model_validate(data)

    # ------------------------------------------------------------------ #
    # PAYMENTS
    # ------------------------------------------------------------------ #

    async def pay_to_loop_till(
        self,
        merchant_till: str,
        receiving_till: str,
        account_number: str,
        amount: str,
        txn_reference: str,
    ) -> PaymentSuccessData:
        """
        Pay from LOOP till to another LOOP merchant till.
        Source: Pay to LOOP till API v1.0 — MRCHNT_PAYMENTS
        """
        signed = self._build_signed_params({
            "merchantTill": merchant_till,
            "merchantRcvTill": receiving_till,
            "accountNumber": account_number,
            "amount": amount,
            "channel": "LOOP",
        })

        payload = {
            "serviceCode": "MRCHNT_PAYMENTS",
            "txnReference": txn_reference,
            "requestParameters": signed,
        }

        body = await self._post("pay_to_loop_till", payload, "pay_to_loop_till")
        data = body.get("data", {})
        return PaymentSuccessData.model_validate(data)

    async def pay_to_mpesa_till(
        self,
        merchant_till: str,
        mpesa_till: str,
        account_number: str,
        amount: str,
        txn_reference: str,
    ) -> PaymentSuccessData:
        """
        Pay from LOOP BIZ to M-Pesa buy goods till.
        Source: Pay to M-Pesa Till API v1.0 — MRCHNT_PAYMENTS
        """
        signed = self._build_signed_params({
            "merchantTill": merchant_till,
            "merchantRcvTill": mpesa_till,
            "accountNumber": account_number,
            "amount": amount,
            "channel": "LOOP",
        })

        payload = {
            "serviceCode": "MRCHNT_PAYMENTS",
            "txnReference": txn_reference,
            "requestParameters": signed,
        }

        body = await self._post("pay_to_mpesa_till", payload, "pay_to_mpesa_till")
        data = body.get("data", {})
        return PaymentSuccessData.model_validate(data)

    async def pay_to_paybill(
        self,
        merchant_till: str,
        paybill_number: str,
        account_number: str,
        amount: str,
        txn_reference: str,
    ) -> PaymentSuccessData:
        """
        Pay from LOOP till to M-Pesa paybill.
        Source: Pay To Paybill API v1.0 — MRCHNT_PAYMENTS
        """
        signed = self._build_signed_params({
            "merchantTill": merchant_till,
            "merchantRcvTill": paybill_number,
            "accountNumber": account_number,
            "amount": amount,
            "channel": "LOOP",
        })

        payload = {
            "serviceCode": "MRCHNT_PAYMENTS",
            "txnReference": txn_reference,
            "requestParameters": signed,
        }

        body = await self._post("pay_to_paybill", payload, "pay_to_paybill")
        data = body.get("data", {})
        return PaymentSuccessData.model_validate(data)

    async def send_money_loop(
        self,
        merchant_till: str,
        recipient_phone: str,
        amount: str,
        purpose: str,
        txn_reference: str,
    ) -> SendMoneySuccessData:
        """
        Send money to recipient LOOP wallet.
        Source: Send Money - Loop API v1.0 — MRCHNT_SENDMONEY (channel=LOOP)
        Note: Uses /services/process-service-request2 (different path from other send money APIs)
        SENSITIVE: transfer executed immediately.
        """
        signed = self._build_signed_params({
            "channel": "LOOP",
            "merchantTill": merchant_till,
            "recipientMobileNo": recipient_phone,
            "amount": amount,
            "purposeOfPayment": purpose,
        })

        payload = {
            "serviceCode": "MRCHNT_SENDMONEY",
            "txnReference": txn_reference,
            "requestParameters": signed,
        }

        body = await self._post("send_money_loop", payload, "send_money_loop")
        data = body.get("data", {})
        return SendMoneySuccessData.model_validate(data)

    async def send_money_mpesa(
        self,
        merchant_till: str,
        recipient_phone: str,
        amount: str,
        purpose: str,
        txn_reference: str,
    ) -> SendMoneySuccessData:
        """
        Send money to recipient M-Pesa account.
        Source: Send Money - M-Pesa API v1.0 — MRCHNT_SENDMONEY (channel=MPESA)
        SENSITIVE: transfer executed immediately.
        """
        signed = self._build_signed_params({
            "channel": "MPESA",
            "merchantTill": merchant_till,
            "recipientMobileNo": recipient_phone,
            "amount": amount,
            "purposeOfPayment": purpose,
        })

        payload = {
            "serviceCode": "MRCHNT_SENDMONEY",
            "txnReference": txn_reference,
            "requestParameters": signed,
        }

        body = await self._post("send_money_mpesa", payload, "send_money_mpesa")
        data = body.get("data", {})
        return SendMoneySuccessData.model_validate(data)

    async def send_money_pesalink(
        self,
        merchant_till: str,
        recipient_phone: str,
        amount: str,
        purpose: str,
        txn_reference: str,
    ) -> SendMoneySuccessData:
        """
        Send money to bank account via PesaLink.
        Source: Send Money Pesalink API v1.0 — MRCHNT_SENDMONEY (channel=PESALINK)
        SENSITIVE: transfer executed immediately.
        """
        signed = self._build_signed_params({
            "channel": "PESALINK",
            "merchantTill": merchant_till,
            "recipientMobileNo": recipient_phone,
            "amount": amount,
            "purposeOfPayment": purpose,
        })

        payload = {
            "serviceCode": "MRCHNT_SENDMONEY",
            "txnReference": txn_reference,
            "requestParameters": signed,
        }

        body = await self._post("send_money_pesalink", payload, "send_money_pesalink")
        data = body.get("data", {})
        return SendMoneySuccessData.model_validate(data)
