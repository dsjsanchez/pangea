from django.urls import path

from . import views

urlpatterns = [
    path("delivery/settings/", views.DeliverySettingsView.as_view(), name="delivery-settings"),
    path("orders/<uuid:order_id>/delivery/", views.OrderDeliveryView.as_view(), name="order-delivery"),
]
