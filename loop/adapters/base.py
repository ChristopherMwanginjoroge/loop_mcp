"""
LOOP API Adapter — Abstract Base.

Defines the contract for all LOOP API operations.
Only methods corresponding to documented LOOP APIs are included.

No balances, refunds, or other undocumented capabilities.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from loop.models import (
    HistorySuccessData,
    InquirySuccessData,
    LoopPromptSuccessData,
    MpesaPromptSuccessData,
    PaymentSuccessData,
    SendMoneySuccessData,
)


class BaseLoopAdapter(ABC):
    """Abstract adapter for the LOOP API."""

    # ------------------------------------------------------------------ #
    # COLLECTIONS
    # ------------------------------------------------------------------ #

    @abstractmethod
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
        Initiate M-Pesa STK Push (Mpesa Prompt).
        Source: Mpesa Prompt API v2.0 — NEO_MRCHNT_STK
        Async: outcome via webhook callback.
        """
        ...

    @abstractmethod
    async def initiate_loop_prompt(
        self,
        merchant_till: str,
        customer_phone: str,
        amount: str,
        reason: str,
        callback_url: str,
        txn_reference: str,
    ) -> Any:
        """
        Initiate LOOP Request-to-Pay prompt.
        Source: LOOP Prompt API v2 — NEO_MRCHNT_RTP (PROTOTYPED)
        Async: outcome via webhook callback.
        """
        ...

    # ------------------------------------------------------------------ #
    # TRANSACTIONS
    # ------------------------------------------------------------------ #

    @abstractmethod
    async def get_transaction_status(
        self,
        merchant_till: str,
        original_txn_reference: str,
        inquiry_txn_reference: str,
    ) -> InquirySuccessData:
        """
        Look up status of a transaction by its original reference.
        Source: Merchant Transaction Inquiry API v1.0.0 — MRCHNT_TXN_INQUIRY
        Synchronous / read-only.
        """
        ...

    @abstractmethod
    async def list_transactions(
        self,
        merchant_till: str,
        limit: int,
        txn_reference: str,
    ) -> HistorySuccessData:
        """
        Retrieve recent transaction history for a merchant till.
        Source: MerchantTransactionHistory API v1.0.0 — MRCHNT_TXN_HISTORY
        Synchronous / read-only.
        """
        ...

    # ------------------------------------------------------------------ #
    # PAYMENTS
    # ------------------------------------------------------------------ #

    @abstractmethod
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
        Synchronous.
        """
        ...

    @abstractmethod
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
        Synchronous.
        """
        ...

    @abstractmethod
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
        Synchronous.
        """
        ...

    @abstractmethod
    async def send_money_loop(
        self,
        merchant_till: str,
        recipient_phone: str,
        amount: str,
        purpose: str,
        txn_reference: str,
    ) -> SendMoneySuccessData:
        """
        Send money from LOOP BIZ to recipient LOOP wallet.
        Source: Send Money - Loop API v1.0 — MRCHNT_SENDMONEY (channel=LOOP)
        Synchronous. Transfer executed immediately.
        SENSITIVE operation.
        """
        ...

    @abstractmethod
    async def send_money_mpesa(
        self,
        merchant_till: str,
        recipient_phone: str,
        amount: str,
        purpose: str,
        txn_reference: str,
    ) -> SendMoneySuccessData:
        """
        Send money from LOOP BIZ to recipient M-Pesa account.
        Source: Send Money - M-Pesa API v1.0 — MRCHNT_SENDMONEY (channel=MPESA)
        Synchronous. Transfer executed immediately.
        SENSITIVE operation.
        """
        ...

    @abstractmethod
    async def send_money_pesalink(
        self,
        merchant_till: str,
        recipient_phone: str,
        amount: str,
        purpose: str,
        txn_reference: str,
    ) -> SendMoneySuccessData:
        """
        Send money from LOOP BIZ to bank account via PesaLink.
        Source: Send Money Pesalink API v1.0 — MRCHNT_SENDMONEY (channel=PESALINK)
        Synchronous. Transfer executed immediately.
        SENSITIVE operation.
        """
        ...
