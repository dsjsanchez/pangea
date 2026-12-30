from decimal import Decimal

from rest_framework import serializers

from apps.catalog.serializers import StoreSerializer


class CartItemWriteSerializer(serializers.Serializer):
    market_id = serializers.IntegerField(min_value=1)
    offer_id = serializers.IntegerField(min_value=1)
    product_unit_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=10_000)


class CartMarketSerializer(serializers.Serializer):
    market_id = serializers.IntegerField(min_value=1)


class CartQuerySerializer(serializers.Serializer):
    market_id = serializers.IntegerField(min_value=1, required=False)


class CartItemUpdateSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=10_000)


class CartItemSerializer(serializers.Serializer):
    """Serializa un CartLine (ver services.load_lines)."""

    id = serializers.IntegerField(source="item.id")
    offer_id = serializers.IntegerField(source="offer.id")
    product_id = serializers.IntegerField(source="offer.product_id")
    product_name = serializers.CharField(source="offer.product.name")
    product_unit_id = serializers.IntegerField(source="item.product_unit_id")
    unit_name = serializers.CharField(source="item.product_unit.sale_unit.name")
    store = StoreSerializer(source="offer.store")
    quantity = serializers.IntegerField(source="item.quantity")
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, allow_null=True)
    line_total = serializers.DecimalField(max_digits=14, decimal_places=2)
    available_stock = serializers.SerializerMethodField()
    issues = serializers.ListField(child=serializers.CharField())

    def get_available_stock(self, line) -> int:
        factor = line.item.product_unit.sale_unit.factor
        return max(line.offer.available_stock // factor, 0)


class CartSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    market_id = serializers.IntegerField()
    market_name = serializers.CharField()
    items = CartItemSerializer(many=True)
    subtotal = serializers.DecimalField(max_digits=14, decimal_places=2)
    has_issues = serializers.BooleanField()


def serialize_cart(cart, lines) -> dict:
    subtotal = sum((line.line_total for line in lines), Decimal("0.00"))
    data = {
        "id": cart.id,
        "market_id": cart.market_id,
        "market_name": cart.market.name,
        "items": lines,
        "subtotal": subtotal,
        "has_issues": any(line.issues for line in lines),
    }
    return CartSerializer(data).data
