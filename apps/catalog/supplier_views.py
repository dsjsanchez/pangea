import secrets

from drf_spectacular.utils import extend_schema
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import DomainError
from apps.inventory.services import set_stock

from . import csv_import
from .models import Category, Offer, Product, ProductUnit
from .permissions import IsSupplier
from .services import get_default_sale_unit, set_offer_unit_price
from .supplier_serializers import (
    SupplierOfferCreateSerializer,
    SupplierOfferSerializer,
    SupplierOfferUpdateSerializer,
    SupplierStoreSerializer,
)


class CsvImportSerializer(serializers.Serializer):
    file = serializers.FileField()


@extend_schema(tags=["supplier"])
class SupplierMeView(APIView):
    permission_classes = [IsSupplier]

    @extend_schema(responses=SupplierStoreSerializer)
    def get(self, request):
        return Response(SupplierStoreSerializer(request.user.store).data)


def _generate_sku(store, name: str) -> str:
    import re

    base = re.sub(r"[^A-Za-z0-9]+", "-", f"{store.slug}-{name}").strip("-").upper()[:40]
    for _ in range(5):
        candidate = f"{base}-{secrets.token_hex(3).upper()}"
        if not Product.objects.filter(internal_sku=candidate).exists():
            return candidate
    raise RuntimeError("No se pudo generar un SKU único.")


@extend_schema(tags=["supplier"])
class SupplierOfferViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    mixins.UpdateModelMixin, viewsets.GenericViewSet,
):
    permission_classes = [IsSupplier]
    serializer_class = SupplierOfferSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Offer.objects.none()
        return (
            Offer.objects.filter(store=self.request.user.store)
            .select_related("product", "product__category", "inventory")
            .prefetch_related("unit_prices", "product__product_units__sale_unit", "market_selections")
            .order_by("-updated_at")
        )

    @extend_schema(request=SupplierOfferCreateSerializer, responses={201: SupplierOfferSerializer})
    def create(self, request, *args, **kwargs):
        serializer = SupplierOfferCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        store = request.user.store
        category = Category.objects.filter(slug=d.get("category_slug")).first() if d.get("category_slug") else None
        product = Product.objects.create(
            name=d["name"],
            brand=d.get("brand", ""),
            barcode=d.get("barcode", ""),
            description=d.get("description", ""),
            category=category,
            internal_sku=_generate_sku(store, d["name"]),
            is_provisional=True,
        )
        offer = Offer.objects.create(product=product, store=store, supplier_sku=d.get("supplier_sku", ""))
        product_unit = ProductUnit.objects.create(product=product, sale_unit=get_default_sale_unit())
        set_offer_unit_price(offer, product_unit, d["price"], source="supplier", actor=request.user)
        set_stock(offer, d["stock"], actor=request.user, reason="supplier create")
        offer = self.get_queryset().get(pk=offer.pk)
        return Response(SupplierOfferSerializer(offer).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=SupplierOfferUpdateSerializer, responses=SupplierOfferSerializer)
    def partial_update(self, request, *args, **kwargs):
        offer = self.get_object()
        serializer = SupplierOfferUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        for item in d.get("unit_prices", []):
            product_unit = ProductUnit.objects.filter(
                pk=item["product_unit"], product=offer.product, is_active=True
            ).first()
            if product_unit is None:
                raise DomainError(
                    "Esa unidad de venta no está habilitada para este producto.", code="invalid_product_unit"
                )
            set_offer_unit_price(offer, product_unit, item["price"], source="supplier", actor=request.user)
        if "stock" in d:
            set_stock(offer, d["stock"], actor=request.user, reason="supplier update")
        if "is_active" in d:
            offer.is_active = d["is_active"]
            offer.save(update_fields=["is_active", "updated_at"])
            if not offer.is_active:
                offer.market_selections.all().delete()
                if not offer.product.market_selections.exists():
                    offer.product.is_provisional = True
                    offer.product.save(update_fields=["is_provisional", "updated_at"])
        offer = self.get_queryset().get(pk=offer.pk)
        return Response(SupplierOfferSerializer(offer).data)

    def update(self, request, *args, **kwargs):
        raise DomainError("Use PATCH para actualizar precio, stock o estado.", code="method_not_allowed")

    def get_object(self):
        obj = self.get_queryset().filter(pk=self.kwargs["pk"]).first()
        if obj is None:
            raise NotFound()
        return obj


@extend_schema(tags=["supplier"])
class SupplierCsvImportView(APIView):
    permission_classes = [IsSupplier]
    parser_classes = [MultiPartParser, FormParser]
    serializer_class = CsvImportSerializer

    @extend_schema(request=CsvImportSerializer)
    def post(self, request):
        uploaded = request.FILES.get("file")
        if uploaded is None:
            raise DomainError("Adjunte un archivo CSV en el campo 'file'.", code="file_required")
        try:
            csv_import.validate_upload(uploaded)
        except Exception as exc:
            raise DomainError(str(exc), code="invalid_file")
        report = csv_import.import_supplier_products(uploaded.read(), request.user.store, actor=request.user)
        return Response(
            {"rows": report.rows, "created": report.created, "updated": report.updated, "errors": report.errors},
            status=status.HTTP_200_OK if report.ok else status.HTTP_400_BAD_REQUEST,
        )
