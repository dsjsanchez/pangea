from django.db.models import F, Min, Q
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets
from rest_framework.permissions import AllowAny

from .models import Category, Product, Store
from .pagination import CatalogPagination
from .serializers import (
    CategorySerializer,
    ProductDetailSerializer,
    ProductFilterSerializer,
    ProductListSerializer,
    StoreSerializer,
)


class PublicReadOnlyViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [AllowAny]
    authentication_classes: list = []


@extend_schema(tags=["catalog"])
class CategoryViewSet(PublicReadOnlyViewSet):
    serializer_class = CategorySerializer
    queryset = Category.objects.filter(is_active=True).order_by("name", "id")


@extend_schema(tags=["catalog"])
class StoreViewSet(PublicReadOnlyViewSet):
    serializer_class = StoreSerializer
    queryset = Store.objects.filter(status=Store.Status.ACTIVE).order_by("name", "id")


def _by_id_or_slug(model, value):
    lookup = {"pk": int(value)} if value.isdigit() else {"slug": value}
    return model.objects.filter(**lookup).first()


@extend_schema(tags=["catalog"])
class ProductViewSet(PublicReadOnlyViewSet):
    """Solo se listan productos con una oferta elegida por el administrador (selected_offer)."""

    queryset = Product.objects.none()
    pagination_class = CatalogPagination

    def get_serializer_class(self):
        return ProductDetailSerializer if self.action == "retrieve" else ProductListSerializer

    def get_queryset(self):
        qs = (
            Product.objects.filter(
                status=Product.Status.ACTIVE,
                selected_offer__isnull=False,
                selected_offer__is_active=True,
                selected_offer__store__status="ACTIVE",
            )
            .select_related("category", "selected_offer", "selected_offer__store", "selected_offer__inventory")
            .prefetch_related("selected_offer__unit_prices__product_unit__sale_unit")
            .annotate(
                min_unit_price=Min(
                    "selected_offer__unit_prices__price",
                    filter=Q(
                        selected_offer__unit_prices__is_active=True,
                        selected_offer__unit_prices__product_unit__is_active=True,
                    ),
                )
            )
        )
        if self.action != "list":
            return qs
        params = ProductFilterSerializer(data=self.request.query_params)
        params.is_valid(raise_exception=True)
        p = params.validated_data

        if p.get("min_price") is not None:
            qs = qs.filter(min_unit_price__gte=p["min_price"])
        if p.get("max_price") is not None:
            qs = qs.filter(min_unit_price__lte=p["max_price"])
        if p.get("in_stock"):
            qs = qs.filter(selected_offer__inventory__stock_on_hand__gt=F("selected_offer__inventory__reserved"))
        if "category" in p:
            category = _by_id_or_slug(Category, p["category"])
            if category is None:
                return qs.none()
            qs = qs.filter(Q(category_id=category.pk) | Q(category__parent_id=category.pk))
        for term in p.get("search", "").split()[:5]:
            qs = qs.filter(Q(name__icontains=term) | Q(brand__icontains=term) | Q(barcode=term))

        ordering = {
            "name": ["name"],
            "-name": ["-name"],
            "price": ["min_unit_price"],
            "-price": ["-min_unit_price"],
            "newest": ["-created_at"],
        }[p.get("ordering", "name")]
        return qs.order_by(*ordering, "id")  # id garantiza orden estable

    @extend_schema(parameters=[ProductFilterSerializer])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)
