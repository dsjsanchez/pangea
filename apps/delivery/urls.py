from django.urls import path

from . import views

urlpatterns = [
    path("orders/<uuid:order_id>/delivery/", views.OrderDeliveryView.as_view(), name="order-delivery"),
]
