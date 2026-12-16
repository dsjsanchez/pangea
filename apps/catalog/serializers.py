from rest_framework import serializers

from .models import Category, Offer, Product, Store


class StoreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Store
        fields = ["id", "name", "slug"]


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "parent"]


class CategoryRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug"]


class ProductListSerializer(serializers.ModelSerializer):
    """Catálogo público: un único precio/proveedor por producto (el que eligió el administrador)."""

    category = CategoryRefSerializer(read_only=True)
    offer_id = serializers.IntegerField(source="selected_offer.id", read_only=True)
    price = serializers.DecimalField(source="selected_offer.price", max_digits=12, decimal_places=2, read_only=True)
    provider_name = serializers.CharField(source="selected_offer.store.name", read_only=True)
    available = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "brand",
            "barcode",
            "unit",
            "image",
            "category",
            "offer_id",
            "price",
            "provider_name",
            "available",
        ]

    def get_available(self, obj) -> bool:
        inv = getattr(obj.selected_offer, "inventory", None)
        return bool(inv and inv.available > 0)


class ProductDetailSerializer(ProductListSerializer):
    class Meta(ProductListSerializer.Meta):
        fields = [*ProductListSerializer.Meta.fields, "description"]


class ProductFilterSerializer(serializers.Serializer):
    """Parámetros de consulta del listado de productos (validados -> 400 si son inválidos)."""

    ORDERINGS = ("name", "-name", "price", "-price", "newest")

    search = serializers.CharField(required=False, max_length=100)
    category = serializers.CharField(required=False, max_length=160, help_text="ID o slug")
    min_price = serializers.DecimalField(required=False, max_digits=12, decimal_places=2, min_value=0)
    max_price = serializers.DecimalField(required=False, max_digits=12, decimal_places=2, min_value=0)
    in_stock = serializers.BooleanField(required=False)
    ordering = serializers.ChoiceField(required=False, choices=[(o, o) for o in ORDERINGS])

    def validate(self, attrs):
        lo, hi = attrs.get("min_price"), attrs.get("max_price")
        if lo is not None and hi is not None and lo > hi:
            raise serializers.ValidationError("min_price no puede superar max_price.")
        return attrs


class OfferSerializer(serializers.ModelSerializer):
    """Uso interno/administrativo (p. ej. que el admin compare ofertas de un producto)."""

    store = StoreSerializer(read_only=True)
    product_id = serializers.IntegerField(read_only=True)
    stock = serializers.SerializerMethodField()

    class Meta:
        model = Offer
        fields = ["id", "product_id", "store", "supplier_sku", "price", "is_active", "stock", "updated_at"]

    def get_stock(self, obj) -> int:
        inv = getattr(obj, "inventory", None)
        return inv.available if inv else 0
