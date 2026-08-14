from django.urls import path
from . import views

app_name = "loop_integration"

urlpatterns = [
    path("pay/<int:order_id>/", views.initiate_payment, name="initiate_payment"),
    path("pending/<int:order_id>/", views.payment_pending, name="payment_pending"),
    path("status/<int:order_id>/", views.check_payment_status, name="check_payment_status"),
    path("webhook/", views.loop_webhook, name="loop_webhook"),
]
