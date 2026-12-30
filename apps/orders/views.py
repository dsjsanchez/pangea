import re

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import ConflictError, DomainError
from apps.common.throttles import SettingsScopedRateThrottle

from . import services
from .models import Order
from .serializers import (
    CancelSerializer,
    OrderCreateSerializer,
    OrderDetailSerializer,
    OrderSerializer,
    QuoteRequestSerializer,
    QuoteSerializer,
)

IDEMPOTENCY_KEY_RE = re.compile(r"^[A-Za-z0-9._:-]{8,64}$")


@extend_schema(tags=["checkout"])
class QuoteView(APIView):
    throttle_classes = [SettingsScopedRateThrottle]
    throttle_scope = "checkout"

    @extend_schema(request=QuoteRequestSerializer, responses={201: QuoteSerializer})
    def post(self, request):
        serializer = QuoteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        quote = services.create_quote(request.user, serializer.validated_data["address_id"])
        return Response(QuoteSerializer(quote).data, status=status.HTTP_201_CREATED)


@extend_schema(tags=["orders"])
class OrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    throttle_classes = [SettingsScopedRateThrottle]
    throttle_scope = "checkout"

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Order.objects.none()
        # Siempre filtrado por propietario: un ID ajeno devuelve 404.
        qs = Order.objects.filter(user=self.request.user).select_related("market").prefetch_related("items")
        if self.action == "retrieve":
            qs = qs.prefetch_related("history")
        return qs

    def get_serializer_class(self):
        return OrderDetailSerializer if self.action == "retrieve" else OrderSerializer

    @extend_schema(
        request=OrderCreateSerializer,
        parameters=[OpenApiParameter("Idempotency-Key", str, OpenApiParameter.HEADER, required=True)],
        responses={201: OrderDetailSerializer, 200: OrderDetailSerializer},
        description="201 si se crea; 200 si la misma Idempotency-Key y cuerpo ya crearon el pedido; 409 si la "
        "cotización venció/cambió (el detalle incluye `quote` nueva), hay conflicto de stock o de idempotencia.",
    )
    def create(self, request):
        key = request.headers.get("Idempotency-Key", "")
        if not IDEMPOTENCY_KEY_RE.match(key):
            raise DomainError(
                "Cabecera Idempotency-Key obligatoria (8-64 caracteres: letras, números . _ : -).",
                code="idempotency_key_required",
            )
        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            order, created = services.create_order(request.user, key, serializer.validated_data["quote_id"])
        except services.QuoteConflict as exc:
            quote = QuoteSerializer(exc.quote).data if exc.quote else None
            raise ConflictError(exc.message, code=exc.code, details={"quote": quote})
        order = self.get_queryset().prefetch_related("history").get(pk=order.pk)
        body = OrderDetailSerializer(order, context={"request": request}).data
        return Response(body, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @extend_schema(request=CancelSerializer, responses=OrderDetailSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        order = self.get_object()
        serializer = CancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.cancel_order(
            order.pk, request.user, serializer.validated_data.get("reason", ""), by_customer=True
        )
        order = self.get_queryset().prefetch_related("history").get(pk=order.pk)
        return Response(OrderDetailSerializer(order).data)
