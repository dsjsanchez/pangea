from rest_framework import serializers

from .models import Order, OrderItem, OrderStatusHistory, Quote


class QuoteRequestSerializer(serializers.Serializer):
    address_id = serializers.IntegerField(min_value=1)


class QuoteSerializer(serializers.ModelSerializer):
    market_id = serializers.IntegerField(source="market.id", read_only=True)
    market_name = serializers.CharField(source="market.name", read_only=True)
    address_id = serializers.IntegerField(read_only=True)
    lines = serializers.ListField(child=serializers.DictField(), read_only=True)

    class Meta:
        model = Quote
        fields = [
            "id",
            "market_id",
            "market_name",
            "address_id",
            "lines",
            "currency",
            "subtotal",
            "tax_total",
            "delivery_fee",
            "delivery_truck_surcharge",
            "delivery_requires_truck",
            "total",
            "delivery_zone",
            "expires_at",
        ]


class OrderCreateSerializer(serializers.Serializer):
    quote_id = serializers.UUIDField()


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = [
            "id",
            "offer",
            "product_name",
            "product_sku",
            "product_brand",
            "provider_name",
            "unit",
            "unit_factor",
            "quantity",
            "unit_price",
            "tax_rate",
            "tax_amount",
            "line_total",
        ]


class OrderHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderStatusHistory
        fields = ["from_status", "to_status", "reason", "created_at"]


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    shipping = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "market",
            "market_name",
            "status",
            "currency",
            "subtotal",
            "tax_total",
            "delivery_fee",
            "delivery_truck_surcharge",
            "delivery_requires_truck",
            "total",
            "shipping",
            "items",
            "refund_status",
            "payment_expires_at",
            "paid_at",
            "cancelled_at",
            "created_at",
            "updated_at",
        ]

    def get_shipping(self, obj) -> dict:
        return {
            "address_line": obj.shipping_address_line,
            "city": obj.shipping_city,
            "reference": obj.shipping_reference,
            "latitude": obj.shipping_latitude,
            "longitude": obj.shipping_longitude,
            "zone": obj.delivery_zone,
        }


class OrderDetailSerializer(OrderSerializer):
    history = OrderHistorySerializer(many=True, read_only=True)

    class Meta(OrderSerializer.Meta):
        fields = [*OrderSerializer.Meta.fields, "history"]


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=255)
