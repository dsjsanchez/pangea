from decimal import Decimal

from rest_framework import serializers

from apps.catalog.serializers import StoreSerializer


class CartItemWriteSerializer(serializers.Serializer):
    offer_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=10_000)


class CartItemUpdateSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=10_000)


class CartItemSerializer(serializers.Serializer):
    """Serializa un CartLine (ver services.load_lines)."""

    id = serializers.IntegerField(source="item.id")
    offer_id = serializers.IntegerField(source="offer.id")
    product_id = serializers.IntegerField(source="offer.product_id")
    product_name = serializers.CharField(source="offer.product.name")
    unit = serializers.CharField(source="offer.product.unit")
    store = StoreSerializer(source="offer.store")
    quantity = serializers.IntegerField(source="item.quantity")
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2)
    line_total = serializers.DecimalField(max_digits=14, decimal_places=2)
    availability = serializers.CharField(source="offer.effective_availability")
    issues = serializers.ListField(child=serializers.CharField())


class CartSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    items = CartItemSerializer(many=True)
    subtotal = serializers.DecimalField(max_digits=14, decimal_places=2)
    has_issues = serializers.BooleanField()


def serialize_cart(cart, lines) -> dict:
    subtotal = sum((line.line_total for line in lines), Decimal("0.00"))
    data = {
        "id": cart.id,
        "items": lines,
        "subtotal": subtotal,
        "has_issues": any(line.issues for line in lines),
    }
    return CartSerializer(data).data
