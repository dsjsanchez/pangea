from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .models import CartItem
from .serializers import (
    CartItemUpdateSerializer,
    CartItemWriteSerializer,
    CartMarketSerializer,
    CartQuerySerializer,
    CartSerializer,
    serialize_cart,
)


def _cart_response(user, http_status=status.HTTP_200_OK):
    cart = services.get_active_cart(user)
    return Response(serialize_cart(cart, services.load_lines(cart)), status=http_status)


@extend_schema(tags=["cart"])
class CartView(APIView):
    @extend_schema(responses=CartSerializer)
    def get(self, request):
        serializer = CartQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        cart = services.get_active_cart(request.user, serializer.validated_data.get("market_id"))
        return Response(serialize_cart(cart, services.load_lines(cart)))


@extend_schema(tags=["cart"])
class CartMarketView(APIView):
    @extend_schema(request=CartMarketSerializer, responses=CartSerializer)
    def put(self, request):
        serializer = CartMarketSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cart = services.set_cart_market(request.user, serializer.validated_data["market_id"])
        return Response(serialize_cart(cart, services.load_lines(cart)))


@extend_schema(tags=["cart"])
class CartItemCreateView(APIView):
    @extend_schema(request=CartItemWriteSerializer, responses={201: CartSerializer})
    def post(self, request):
        serializer = CartItemWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.add_item(request.user, **serializer.validated_data)
        return _cart_response(request.user, status.HTTP_201_CREATED)


@extend_schema(tags=["cart"])
class CartItemDetailView(APIView):
    def _item(self, request, pk):
        item = CartItem.objects.filter(pk=pk, cart__user=request.user, cart__is_active=True).first()
        if item is None:
            raise NotFound()
        return item

    @extend_schema(request=CartItemUpdateSerializer, responses=CartSerializer)
    def patch(self, request, pk):
        item = self._item(request, pk)
        serializer = CartItemUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.set_quantity(item, serializer.validated_data["quantity"])
        return _cart_response(request.user)

    @extend_schema(responses={200: CartSerializer})
    def delete(self, request, pk):
        self._item(request, pk).delete()
        return _cart_response(request.user)
