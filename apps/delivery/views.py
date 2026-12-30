from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import NotFoundError
from apps.orders.models import Order

from .models import Delivery, DeliveryPricing
from .serializers import DeliverySerializer


class DeliverySettingsSerializer(serializers.Serializer):
    requires_location = serializers.BooleanField()


@extend_schema(tags=["delivery"])
class DeliverySettingsView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(responses=DeliverySettingsSerializer)
    def get(self, request):
        pricing = DeliveryPricing.objects.get(pk=1)
        return Response({"requires_location": pricing.method != DeliveryPricing.Method.LEGACY})


@extend_schema(tags=["delivery"])
class OrderDeliveryView(APIView):
    @extend_schema(responses=DeliverySerializer)
    def get(self, request, order_id):
        if not Order.objects.filter(pk=order_id, user=request.user).exists():
            raise NotFoundError()
        delivery = Delivery.objects.filter(order_id=order_id).first()
        if delivery is None:
            raise NotFoundError("La entrega aún no existe (se crea al confirmarse el pago).", code="delivery_not_created")
        return Response(DeliverySerializer(delivery).data)
