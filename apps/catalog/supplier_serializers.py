from decimal import Decimal

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Category, Offer, Store


class SupplierStoreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Store
        fields = ["id", "name", "slug", "status", "created_at"]
        read_only_fields = fields


class SupplierUnitPriceSerializer(serializers.Serializer):
    """Una unidad de venta habilitada por el administrador para el producto, con el precio
    (si ya lo fijó este proveedor) o null si todavía no lo ha hecho."""

    product_unit_id = serializers.IntegerField()
    sale_unit_id = serializers.IntegerField()
    name = serializers.CharField()
    factor = serializers.IntegerField()
    price = serializers.DecimalField(max_digits=12, decimal_places=2, allow_null=True)
    is_active = serializers.BooleanField()


class SupplierOfferSerializer(serializers.ModelSerializer):
    """Una fila = un producto propio del proveedor; puede venderse en varias unidades (ver unit_prices)."""

    product_id = serializers.IntegerField(source="product.id", read_only=True)
    name = serializers.CharField(source="product.name", read_only=True)
    brand = serializers.CharField(source="product.brand", read_only=True)
    barcode = serializers.CharField(source="product.barcode", read_only=True)
    category = serializers.SlugRelatedField(source="product.category", slug_field="slug", read_only=True)
    is_provisional = serializers.BooleanField(source="product.is_provisional", read_only=True)
    is_selected = serializers.SerializerMethodField(
        help_text="Si el administrador eligió esta oferta para el cliente en algún mercado."
    )
    stock = serializers.SerializerMethodField()
    unit_prices = serializers.SerializerMethodField()

    class Meta:
        model = Offer
        fields = [
            "id", "product_id", "name", "brand", "barcode", "category", "supplier_sku",
            "unit_prices", "stock", "is_active", "is_provisional", "is_selected", "updated_at",
        ]

    def get_stock(self, obj) -> int:
        inv = getattr(obj, "inventory", None)
        return inv.stock_on_hand if inv else 0

    def get_is_selected(self, obj) -> bool:
        return bool(list(obj.market_selections.all()))

    @extend_schema_field(SupplierUnitPriceSerializer(many=True))
    def get_unit_prices(self, obj) -> list[dict]:
        priced = {up.product_unit_id: up for up in obj.unit_prices.all()}
        rows = []
        for pu in obj.product.product_units.filter(is_active=True).select_related("sale_unit"):
            existing = priced.get(pu.pk)
            rows.append(
                {
                    "product_unit_id": pu.pk,
                    "sale_unit_id": pu.sale_unit_id,
                    "name": pu.sale_unit.name,
                    "factor": pu.sale_unit.factor,
                    "price": str(existing.price) if existing else None,
                    "is_active": existing.is_active if existing else False,
                }
            )
        return rows


class SupplierOfferCreateSerializer(serializers.Serializer):
    """Crea el producto (provisional) + la oferta + el stock inicial, todo bajo la tienda del proveedor.

    El precio dado se fija para la unidad de venta por defecto ("Unidad"); el administrador puede
    habilitarle otras unidades de venta al producto durante la revisión."""

    name = serializers.CharField(max_length=255)
    brand = serializers.CharField(max_length=120, required=False, allow_blank=True)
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


class SupplierUnitPriceInputSerializer(serializers.Serializer):
    product_unit = serializers.IntegerField(min_value=1)
    price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"))


class SupplierOfferUpdateSerializer(serializers.Serializer):
    """El proveedor solo puede tocar precios por unidad, stock y si su oferta está activa
    (no el nombre del producto ni qué unidades están habilitadas)."""

    unit_prices = SupplierUnitPriceInputSerializer(many=True, required=False)
    stock = serializers.IntegerField(min_value=0, required=False)
    is_active = serializers.BooleanField(required=False)
