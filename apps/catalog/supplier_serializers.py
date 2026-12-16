from decimal import Decimal

from rest_framework import serializers

from .models import Category, Offer, Store


class SupplierStoreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Store
        fields = ["id", "name", "slug", "status", "created_at"]
        read_only_fields = fields


class SupplierOfferSerializer(serializers.ModelSerializer):
    """Una fila = un producto propio del proveedor con su precio y su stock."""

    product_id = serializers.IntegerField(source="product.id", read_only=True)
    name = serializers.CharField(source="product.name", read_only=True)
    brand = serializers.CharField(source="product.brand", read_only=True)
    unit = serializers.CharField(source="product.unit", read_only=True)
    barcode = serializers.CharField(source="product.barcode", read_only=True)
    category = serializers.SlugRelatedField(source="product.category", slug_field="slug", read_only=True)
    is_provisional = serializers.BooleanField(source="product.is_provisional", read_only=True)
    is_selected = serializers.SerializerMethodField(help_text="Si el administrador eligió esta oferta para el cliente.")
    stock = serializers.SerializerMethodField()

    class Meta:
        model = Offer
        fields = [
            "id", "product_id", "name", "brand", "unit", "barcode", "category",
            "supplier_sku", "price", "stock", "is_active", "is_provisional", "is_selected", "updated_at",
        ]

    def get_stock(self, obj) -> int:
        inv = getattr(obj, "inventory", None)
        return inv.stock_on_hand if inv else 0

    def get_is_selected(self, obj) -> bool:
        return obj.product.selected_offer_id == obj.pk


class SupplierOfferCreateSerializer(serializers.Serializer):
    """Crea el producto (provisional) + la oferta + el stock inicial, todo bajo la tienda del proveedor."""

    name = serializers.CharField(max_length=255)
    brand = serializers.CharField(max_length=120, required=False, allow_blank=True)
    unit = serializers.CharField(max_length=32, required=False, allow_blank=True)
    barcode = serializers.CharField(max_length=32, required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)
    category_slug = serializers.SlugField(required=False, allow_null=True, allow_blank=True)
    supplier_sku = serializers.CharField(max_length=100, required=False, allow_blank=True)
    price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"))
    stock = serializers.IntegerField(min_value=0, default=0)

    def validate_category_slug(self, value):
        if value and not Category.objects.filter(slug=value).exists():
            raise serializers.ValidationError("Categoría inexistente.")
        return value


class SupplierOfferUpdateSerializer(serializers.Serializer):
    """El proveedor solo puede tocar precio, stock y si su oferta está activa (no el nombre del producto)."""

    price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"), required=False)
    stock = serializers.IntegerField(min_value=0, required=False)
    is_active = serializers.BooleanField(required=False)
