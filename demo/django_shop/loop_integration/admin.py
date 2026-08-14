from django.contrib import admin
from .models import LoopPayment


@admin.register(LoopPayment)
class LoopPaymentAdmin(admin.ModelAdmin):
    list_display = [
        "merchant_reference",
        "order",
        "status",
        "loop_status_code",
        "loop_transaction_id",
        "created_at",
    ]
    list_filter = ["status"]
    readonly_fields = [
        "merchant_reference",
        "loop_transaction_id",
        "raw_response",
        "raw_callback",
        "created_at",
        "updated_at",
    ]
    search_fields = ["merchant_reference", "loop_transaction_id"]
