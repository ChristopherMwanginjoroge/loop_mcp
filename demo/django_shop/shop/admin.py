from django.contrib import admin
from .models import Product, Order, OrderItem


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["name", "price", "available", "created_at"]
    list_editable = ["available"]


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ["unit_price", "line_total"]


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["reference", "customer_name", "customer_phone", "total_amount", "status", "created_at"]
    list_filter = ["status"]
    readonly_fields = ["reference", "created_at", "updated_at"]
    inlines = [OrderItemInline]
