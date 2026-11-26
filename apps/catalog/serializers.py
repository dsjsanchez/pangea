from rest_framework import serializers

from .models import Category, Offer, Product, Store


class StoreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Store
        fields = ["id", "name", "slug", "store_type"]


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "parent"]


class CategoryRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug"]


class OfferSerializer(serializers.ModelSerializer):
    store = StoreSerializer(read_only=True)
    availability = serializers.CharField(source="effective_availability", read_only=True)
    availability_guaranteed = serializers.SerializerMethodField()
    product_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Offer
        fields = [
            "id",
            "product_id",
            "store",
            "external_id",
            "price",
            "availability",
            "availability_guaranteed",
            "source_url",
            "last_seen_at",
            "updated_at",
        ]

    def get_availability_guaranteed(self, obj) -> bool:
        return obj.store.store_type == Store.Type.OWN and obj.effective_availability == "AVAILABLE"


class ProductListSerializer(serializers.ModelSerializer):
    category = CategoryRefSerializer(read_only=True)
    min_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "brand",
            "internal_sku",
            "barcode",
            "unit",
            "image",
            "status",
            "category",
            "is_provisional",
            "min_price",
        ]


class ProductDetailSerializer(ProductListSerializer):
    offers = serializers.SerializerMethodField()

    class Meta(ProductListSerializer.Meta):
        fields = [*ProductListSerializer.Meta.fields, "description", "offers"]

    def get_offers(self, obj) -> list:
        offers = (
            Offer.objects.visible().filter(product=obj).select_related("store").order_by("price", "id")
        )
        return OfferSerializer(offers, many=True, context=self.context).data


class ProductFilterSerializer(serializers.Serializer):
    """Parámetros de consulta del listado de productos (validados -> 400 si son inválidos)."""

    ORDERINGS = ("name", "-name", "price", "-price", "newest")

    search = serializers.CharField(required=False, max_length=100)
    category = serializers.CharField(required=False, max_length=160, help_text="ID o slug")
    store = serializers.CharField(required=False, max_length=120, help_text="ID o slug")
    min_price = serializers.DecimalField(required=False, max_digits=12, decimal_places=2, min_value=0)
    max_price = serializers.DecimalField(required=False, max_digits=12, decimal_places=2, min_value=0)
    availability = serializers.ChoiceField(required=False, choices=Offer.Availability.choices)
    ordering = serializers.ChoiceField(required=False, choices=[(o, o) for o in ORDERINGS])

    def validate(self, attrs):
        lo, hi = attrs.get("min_price"), attrs.get("max_price")
        if lo is not None and hi is not None and lo > hi:
            raise serializers.ValidationError("min_price no puede superar max_price.")
        return attrs
