from django.urls import path
from . import views

app_name = "shop"

urlpatterns = [
    path("", views.product_list, name="product_list"),
    path("checkout/<int:product_id>/", views.checkout, name="checkout"),
    path("order/<int:order_id>/", views.order_status, name="order_status"),
]
