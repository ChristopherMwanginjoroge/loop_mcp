import uuid
from decimal import Decimal
from django.db import models


class Product(models.Model):
    """A product available in the shop."""

    name = models.CharField(max_length=200)
    description = models.TextField()
    price = models.DecimalField(max_digits=12, decimal_places=2)
    image_url = models.URLField(blank=True, default="")
    available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} — KES {self.price:,.0f}"

    @classmethod
    def create_demo_laptop(cls):
        """Create the demo laptop product if it does not exist."""
        return cls.objects.get_or_create(
            name="ProBook Laptop",
            defaults={
                "description": (
                    "15.6-inch display, Intel Core i7, 16 GB RAM, 512 GB SSD. "
                    "Ideal for professionals and developers."
                ),
                "price": Decimal("75000.00"),
                "available": True,
            },
        )


class Order(models.Model):
    """A customer order for one or more products."""

    STATUS_PENDING = "pending"
    STATUS_AWAITING_PAYMENT = "awaiting_payment"
    STATUS_PAID = "paid"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_AWAITING_PAYMENT, "Awaiting Payment"),
        (STATUS_PAID, "Paid"),
        (STATUS_FAILED, "Failed"),
    ]

    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    customer_name = models.CharField(max_length=200)
    customer_phone = models.CharField(
        max_length=20,
        help_text="Phone number in format 2547XXXXXXXX",
    )
    customer_email = models.EmailField(blank=True, default="")
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default=STATUS_PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Order {self.reference} — {self.customer_name} — {self.status}"


class OrderItem(models.Model):
    """A single line item in an order."""

    order = models.ForeignKey(Order, related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)

    @property
    def line_total(self):
        return self.unit_price * self.quantity
