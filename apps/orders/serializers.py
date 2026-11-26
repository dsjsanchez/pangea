from rest_framework import serializers

from .models import Order, OrderItem, OrderStatusHistory, Quote

EXTERNAL_WARNING = {
    "code": "external_availability_not_guaranteed",
    "message": "Los productos de supermercados externos pueden no estar disponibles al momento de prepararse.",
}


class QuoteRequestSerializer(serializers.Serializer):
    address_id = serializers.IntegerField(min_value=1)


class QuoteSerializer(serializers.ModelSerializer):
    address_id = serializers.IntegerField(read_only=True)
    warnings = serializers.SerializerMethodField()
    lines = serializers.ListField(child=serializers.DictField(), read_only=True)

    class Meta:
        model = Quote
        fields = [
            "id",
            "address_id",
            "lines",
            "currency",
            "subtotal",
            "tax_total",
            "delivery_fee",
            "total",
            "delivery_zone",
            "has_external_items",
            "warnings",
            "expires_at",
        ]

    def get_warnings(self, obj) -> list[dict]:
        return [EXTERNAL_WARNING] if obj.has_external_items else []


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
            "store_name",
            "store_type",
            "unit",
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
    warnings = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "status",
            "currency",
            "subtotal",
            "tax_total",
            "delivery_fee",
            "total",
            "shipping",
            "items",
            "has_external_items",
            "external_confirmation",
            "refund_status",
            "warnings",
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

    def get_warnings(self, obj) -> list[dict]:
        return [EXTERNAL_WARNING] if obj.has_external_items else []


class OrderDetailSerializer(OrderSerializer):
    history = OrderHistorySerializer(many=True, read_only=True)

    class Meta(OrderSerializer.Meta):
        fields = [*OrderSerializer.Meta.fields, "history"]


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=255)
