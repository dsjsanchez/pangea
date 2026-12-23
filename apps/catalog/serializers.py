from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Category, Offer, OfferUnitPrice, Product, SaleUnit, Store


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


class ProductUnitPriceSerializer(serializers.Serializer):
    """Una unidad de venta disponible para el producto, con el precio que fijó el proveedor curado."""

    product_unit_id = serializers.IntegerField()
    sale_unit_id = serializers.IntegerField()
    name = serializers.CharField()
    factor = serializers.IntegerField()
    price = serializers.DecimalField(max_digits=12, decimal_places=2)
    available = serializers.BooleanField()


class ProductListSerializer(serializers.ModelSerializer):
    """Catálogo público: un único proveedor por producto (el que eligió el administrador),
    que puede vender en varias unidades de venta, cada una con su propio precio."""

    category = CategoryRefSerializer(read_only=True)
    offer_id = serializers.IntegerField(source="selected_offer.id", read_only=True)
    provider_name = serializers.CharField(source="selected_offer.store.name", read_only=True)
    units = serializers.SerializerMethodField()
    price = serializers.SerializerMethodField(help_text="Precio de la unidad más barata (referencia/orden).")
    available = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "brand",
            "barcode",
            "image",
            "category",
            "offer_id",
            "provider_name",
            "units",
            "price",
            "available",
        ]

    def _active_unit_prices(self, obj) -> list[OfferUnitPrice]:
        offer = obj.selected_offer
        if offer is None:
            return []
        return sorted(
            (up for up in offer.unit_prices.all() if up.is_active and up.product_unit.is_active),
            key=lambda up: up.price,
        )

    @extend_schema_field(ProductUnitPriceSerializer(many=True))
    def get_units(self, obj) -> list[dict]:
        inv = getattr(obj.selected_offer, "inventory", None)
        available_stock = inv.available if inv else 0
        return [
            {
                "product_unit_id": up.product_unit_id,
                "sale_unit_id": up.product_unit.sale_unit_id,
                "name": up.product_unit.sale_unit.name,
                "factor": up.product_unit.sale_unit.factor,
                "price": str(up.price),
                "available": available_stock >= up.product_unit.sale_unit.factor,
            }
            for up in self._active_unit_prices(obj)
        ]

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_price(self, obj):
        unit_prices = self._active_unit_prices(obj)
        return str(unit_prices[0].price) if unit_prices else None

    def get_available(self, obj) -> bool:
        return any(u["available"] for u in self.get_units(obj))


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


class SaleUnitSerializer(serializers.ModelSerializer):
    """Cat\u00e1logo global de unidades de venta (solo lectura fuera de Django Admin)."""

    class Meta:
        model = SaleUnit
        fields = ["id", "name", "slug", "factor"]


class OfferUnitPriceSerializer(serializers.ModelSerializer):
    """Uso interno/administrativo: el precio de una oferta para una unidad concreta."""

    sale_unit = SaleUnitSerializer(source="product_unit.sale_unit", read_only=True)

    class Meta:
        model = OfferUnitPrice
        fields = ["id", "product_unit", "sale_unit", "price", "is_active", "updated_at"]


class OfferSerializer(serializers.ModelSerializer):
    """Uso interno/administrativo (p. ej. que el admin compare ofertas de un producto)."""

    store = StoreSerializer(read_only=True)
    product_id = serializers.IntegerField(read_only=True)
    stock = serializers.SerializerMethodField()
    unit_prices = OfferUnitPriceSerializer(many=True, read_only=True)

    class Meta:
        model = Offer
        fields = ["id", "product_id", "store", "supplier_sku", "unit_prices", "is_active", "stock", "updated_at"]

    def get_stock(self, obj) -> int:
        inv = getattr(obj, "inventory", None)
        return inv.available if inv else 0
