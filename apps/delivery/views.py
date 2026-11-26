from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import NotFoundError
from apps.orders.models import Order

from .models import Delivery
from .serializers import DeliverySerializer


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
