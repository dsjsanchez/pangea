from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("orders", views.OrderViewSet, basename="order")

urlpatterns = [path("checkout/quote/", views.QuoteView.as_view(), name="checkout-quote"), *router.urls]
