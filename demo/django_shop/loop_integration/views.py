import json
import logging

from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from shop.models import Order
from .client import LoopClient, LoopAuthError, LoopPaymentError
from .models import LoopPayment

logger = logging.getLogger(__name__)


def initiate_payment(request, order_id):
    """
    Initiate an M-Pesa STK Push for the given order.

    Creates a LoopPayment record, calls LOOP, then redirects to the
    payment-pending page so the customer knows to check their phone.
    """
    order = get_object_or_404(Order, pk=order_id, status=Order.STATUS_PENDING)

    # Idempotency: if a LoopPayment already exists (e.g. page refresh), reuse it.
    loop_payment, created = LoopPayment.objects.get_or_create(order=order)

    if loop_payment.status in (LoopPayment.STATUS_SUCCESS,):
        # Already paid — go straight to order status
        return redirect("shop:order_status", order_id=order.pk)

    client = LoopClient()
    amount = int(order.total_amount)  # LOOP expects integer KES

    try:
        data = client.initiate_stk_push(
            customer_phone=order.customer_phone,
            amount=amount,
            merchant_reference=loop_payment.reference_str,
            description=f"Payment for order {loop_payment.reference_str[:8]}",
        )
        loop_payment.status = LoopPayment.STATUS_PENDING
        loop_payment.raw_response = data
        loop_payment.loop_transaction_id = data.get("transactionId", "")
        loop_payment.loop_status_code = "200"
        loop_payment.save()

        # Update order status
        order.status = Order.STATUS_AWAITING_PAYMENT
        order.save(update_fields=["status", "updated_at"])

        logger.info(
            "STK push initiated successfully",
            extra={
                "order_id": order.pk,
                "merchant_reference": loop_payment.reference_str,
                "loop_transaction_id": loop_payment.loop_transaction_id,
            },
        )

    except LoopAuthError as exc:
        logger.error("LOOP auth error: %s", exc)
        loop_payment.status = LoopPayment.STATUS_FAILED
        loop_payment.loop_message = str(exc)
        loop_payment.save()
        order.status = Order.STATUS_FAILED
        order.save(update_fields=["status", "updated_at"])
        return render(
            request,
            "shop/payment_failed.html",
            {"order": order, "error": "Payment gateway authentication failed. Please contact support."},
        )

    except LoopPaymentError as exc:
        logger.warning(
            "STK push failed with LOOP error",
            extra={"loop_status_code": exc.loop_status_code, "loop_message": exc.loop_message},
        )
        loop_payment.status = LoopPayment.STATUS_FAILED
        loop_payment.loop_status_code = exc.loop_status_code
        loop_payment.loop_message = exc.loop_message
        loop_payment.save()
        order.status = Order.STATUS_FAILED
        order.save(update_fields=["status", "updated_at"])
        return render(
            request,
            "shop/payment_failed.html",
            {"order": order, "error": f"Payment failed: {exc.loop_message}"},
        )

    return redirect("loop_integration:payment_pending", order_id=order.pk)


def payment_pending(request, order_id):
    """Show the payment-pending page while customer completes M-Pesa prompt."""
    order = get_object_or_404(Order, pk=order_id)
    loop_payment = get_object_or_404(LoopPayment, order=order)
    return render(
        request,
        "shop/payment_pending.html",
        {"order": order, "loop_payment": loop_payment},
    )


def check_payment_status(request, order_id):
    """
    AJAX endpoint: poll LOOP for current transaction status.

    Returns JSON:  {"status": "pending" | "success" | "failed", "redirect_url": "..."}
    """
    order = get_object_or_404(Order, pk=order_id)
    loop_payment = get_object_or_404(LoopPayment, order=order)

    if loop_payment.status == LoopPayment.STATUS_SUCCESS:
        return JsonResponse(
            {"status": "success", "redirect_url": f"/order/{order.pk}/"}
        )
    if loop_payment.status == LoopPayment.STATUS_FAILED:
        return JsonResponse({"status": "failed", "redirect_url": f"/order/{order.pk}/"})

    # Still pending — query LOOP
    client = LoopClient()
    try:
        data = client.get_transaction_status(loop_payment.reference_str)
        # Inspect the returned transaction status field
        txn_status = data.get("transactionStatus", "").upper()
        if txn_status == "COMPLETED":
            loop_payment.status = LoopPayment.STATUS_SUCCESS
            loop_payment.loop_transaction_id = data.get("transactionId", loop_payment.loop_transaction_id)
            loop_payment.raw_response = data
            loop_payment.save()
            order.status = Order.STATUS_PAID
            order.save(update_fields=["status", "updated_at"])
            return JsonResponse(
                {"status": "success", "redirect_url": f"/order/{order.pk}/"}
            )
        elif txn_status in ("FAILED", "CANCELLED"):
            loop_payment.status = LoopPayment.STATUS_FAILED
            loop_payment.raw_response = data
            loop_payment.save()
            order.status = Order.STATUS_FAILED
            order.save(update_fields=["status", "updated_at"])
            return JsonResponse(
                {"status": "failed", "redirect_url": f"/order/{order.pk}/"}
            )
        else:
            return JsonResponse({"status": "pending"})

    except LoopPaymentError as exc:
        logger.warning("Status check failed: %s", exc)
        return JsonResponse({"status": "pending"})


@csrf_exempt
@require_POST
def loop_webhook(request):
    """
    LOOP payment callback / webhook receiver.

    LOOP posts the payment result to this URL after the customer
    completes (or declines) the M-Pesa prompt.

    The callback payload schema is provisional per LOOP docs — we store
    the raw body and branch only on fields we are confident about.

    See docs/LOOP_API_INVENTORY.md §"Mpesa Prompt API — Callback"
    """
    try:
        payload = json.loads(request.body)
    except json.JSONDecodeError:
        logger.warning("Received non-JSON webhook payload")
        return HttpResponse(status=400)

    logger.info("LOOP webhook received", extra={"payload_keys": list(payload.keys())})

    # The documented fields we can rely on
    txn_reference = payload.get("txnReference", "") or payload.get("merchantReference", "")
    status_code = str(payload.get("statusCode", ""))

    if not txn_reference:
        logger.warning("Webhook missing txnReference/merchantReference")
        return HttpResponse(status=200)  # Ack to LOOP even on bad payload

    try:
        loop_payment = LoopPayment.objects.select_related("order").get(
            merchant_reference=txn_reference
        )
    except LoopPayment.DoesNotExist:
        logger.warning("Webhook for unknown merchant_reference: %s", txn_reference)
        return HttpResponse(status=200)

    loop_payment.raw_callback = payload
    loop_payment.loop_status_code = status_code

    if status_code == "200":
        loop_payment.status = LoopPayment.STATUS_SUCCESS
        loop_payment.order.status = Order.STATUS_PAID
    else:
        loop_payment.status = LoopPayment.STATUS_FAILED
        loop_payment.loop_message = payload.get("message", "")
        loop_payment.order.status = Order.STATUS_FAILED

    loop_payment.save()
    loop_payment.order.save(update_fields=["status", "updated_at"])

    logger.info(
        "Webhook processed",
        extra={
            "merchant_reference": txn_reference,
            "loop_status_code": status_code,
            "new_payment_status": loop_payment.status,
        },
    )

    # LOOP expects HTTP 200 acknowledgement
    return HttpResponse(status=200)
