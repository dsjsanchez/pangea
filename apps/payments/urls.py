from django.urls import path

from . import views

urlpatterns = [
    path("orders/<uuid:order_id>/payments/", views.OrderPaymentsView.as_view(), name="order-payments"),
    path("webhooks/payments/<slug:provider>/", views.PaymentWebhookView.as_view(), name="payment-webhook"),
]
