import uuid
from django.db import models
from shop.models import Order


class LoopPayment(models.Model):
    """Tracks a LOOP payment attempt linked to an Order."""

    STATUS_INITIATED = "initiated"
    STATUS_PENDING = "pending"      # STK push sent, awaiting customer action
    STATUS_SUCCESS = "success"
    STATUS_FAILED = "failed"
    STATUS_TIMEOUT = "timeout"
    STATUS_CHOICES = [
        (STATUS_INITIATED, "Initiated"),
        (STATUS_PENDING, "Pending (STK sent)"),
        (STATUS_SUCCESS, "Success"),
        (STATUS_FAILED, "Failed"),
        (STATUS_TIMEOUT, "Timeout"),
    ]

    order = models.OneToOneField(
        Order, related_name="loop_payment", on_delete=models.CASCADE
    )
    # merchant_reference is our idempotency key — a UUID we generate
    merchant_reference = models.UUIDField(default=uuid.uuid4, unique=True)
    loop_transaction_id = models.CharField(max_length=200, blank=True, default="")
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_INITIATED
    )
    loop_status_code = models.CharField(max_length=10, blank=True, default="")
    loop_message = models.TextField(blank=True, default="")
    raw_response = models.JSONField(null=True, blank=True)
    raw_callback = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"LoopPayment({self.merchant_reference}) — {self.status}"

    @property
    def reference_str(self) -> str:
        return str(self.merchant_reference)
