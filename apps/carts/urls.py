from django.urls import path

from . import views

urlpatterns = [
    path("cart/", views.CartView.as_view(), name="cart"),
    path("cart/market/", views.CartMarketView.as_view(), name="cart-market"),
    path("cart/items/", views.CartItemCreateView.as_view(), name="cart-item-create"),
    path("cart/items/<int:pk>/", views.CartItemDetailView.as_view(), name="cart-item-detail"),
]
