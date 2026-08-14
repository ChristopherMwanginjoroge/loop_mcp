from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from .models import Product, Order, OrderItem


def product_list(request):
    """Homepage: list all available products."""
    products = Product.objects.filter(available=True)
    return render(request, "shop/product_list.html", {"products": products})


def checkout(request, product_id):
    """Checkout page: customer enters phone number and confirms purchase."""
    product = get_object_or_404(Product, pk=product_id, available=True)

    if request.method == "POST":
        customer_name = request.POST.get("customer_name", "").strip()
        customer_phone = request.POST.get("customer_phone", "").strip()
        customer_email = request.POST.get("customer_email", "").strip()

        # Basic validation
        if not customer_name:
            messages.error(request, "Please enter your name.")
            return render(request, "shop/checkout.html", {"product": product})
        if not customer_phone or not customer_phone.startswith("2547"):
            messages.error(
                request, "Please enter your Safaricom number in format 2547XXXXXXXX."
            )
            return render(request, "shop/checkout.html", {"product": product})

        # Create the order
        order = Order.objects.create(
            customer_name=customer_name,
            customer_phone=customer_phone,
            customer_email=customer_email,
            total_amount=product.price,
            status=Order.STATUS_PENDING,
        )
        OrderItem.objects.create(
            order=order,
            product=product,
            quantity=1,
            unit_price=product.price,
        )

        # Hand off to LOOP payment initiation
        return redirect("loop_integration:initiate_payment", order_id=order.pk)

    return render(request, "shop/checkout.html", {"product": product})


def order_status(request, order_id):
    """Show the current status of an order."""
    order = get_object_or_404(Order, pk=order_id)
    payment = getattr(order, "loop_payment", None)
    return render(
        request,
        "shop/order_status.html",
        {"order": order, "payment": payment},
    )
