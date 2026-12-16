from django.conf import settings
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import NotFoundError
from apps.common.throttles import SettingsScopedRateThrottle
from apps.orders.models import Order

from . import services
from .models import PaymentAttempt
from .serializers import (
    PaymentAttemptSerializer,
    PaymentCreateSerializer,
    ReceiptUploadSerializer,
    WebhookResponseSerializer,
)


@extend_schema(tags=["payments"])
class OrderPaymentsView(APIView):
    throttle_classes = [SettingsScopedRateThrottle]
    throttle_scope = "payments"

    def _order(self, request, order_id):
        order = Order.objects.filter(pk=order_id, user=request.user).first()
        if order is None:
            raise NotFoundError()
        return order

    @extend_schema(responses=PaymentAttemptSerializer(many=True))
    def get(self, request, order_id):
        order = self._order(request, order_id)
        attempts = PaymentAttempt.objects.filter(order=order).order_by("-created_at")
        return Response(PaymentAttemptSerializer(attempts, many=True).data)

    @extend_schema(
        request=PaymentCreateSerializer,
        parameters=[OpenApiParameter("Idempotency-Key", str, OpenApiParameter.HEADER, required=False)],
        responses={201: PaymentAttemptSerializer, 200: PaymentAttemptSerializer},
    )
    def post(self, request, order_id):
        serializer = PaymentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = self._order(request, order_id)
        provider = serializer.validated_data.get("provider", settings.PAYMENT_DEFAULT_PROVIDER)
        key = request.headers.get("Idempotency-Key", "")[:64]
        attempt, created = services.create_payment(order.pk, request.user, provider, key)
        return Response(
            PaymentAttemptSerializer(attempt).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


@extend_schema(tags=["payments"])
class PaymentReceiptUploadView(APIView):
    throttle_classes = [SettingsScopedRateThrottle]
    throttle_scope = "payments"
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(request=ReceiptUploadSerializer, responses=PaymentAttemptSerializer)
    def post(self, request, order_id, payment_id):
        serializer = ReceiptUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        attempt = services.upload_receipt(order_id, payment_id, request.user, serializer.validated_data["receipt"])
        return Response(PaymentAttemptSerializer(attempt).data)


@extend_schema(tags=["payments"])
class PaymentWebhookView(APIView):
    """Sin JWT: la autenticidad se verifica con la firma del proveedor sobre el cuerpo crudo.
    El proveedor 'transfer' no usa este endpoint (confirmación manual por un administrador)."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [SettingsScopedRateThrottle]
    throttle_scope = "webhook"

    @extend_schema(request=None, responses=WebhookResponseSerializer)
    def post(self, request, provider):
        body = request.body  # cuerpo crudo, antes de cualquier parseo
        result = services.handle_webhook(provider, request.headers, body)
        return Response({"result": result})
