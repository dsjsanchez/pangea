from django.db.models import F, Min, Prefetch, Q
from django.utils.functional import cached_property
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny

from .models import Category, Market, MarketProductSelection, Product, Store
from .pagination import CatalogPagination
from .pricing import global_percentage, selling_price_expression
from .serializers import (
    CategorySerializer,
    MarketSerializer,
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
class MarketViewSet(PublicReadOnlyViewSet):
    serializer_class = MarketSerializer
    queryset = Market.objects.filter(is_active=True).order_by("name", "id")


@extend_schema(tags=["catalog"])
class StoreViewSet(PublicReadOnlyViewSet):
    serializer_class = StoreSerializer
    queryset = Store.objects.filter(status=Store.Status.ACTIVE).order_by("name", "id")


def _by_id_or_slug(model, value):
    lookup = {"pk": int(value)} if value.isdigit() else {"slug": value}
    return model.objects.filter(**lookup).first()


@extend_schema(tags=["catalog"])
class ProductViewSet(PublicReadOnlyViewSet):
    """Solo se listan productos con una oferta elegida por el administrador para el mercado."""

    queryset = Product.objects.none()
    pagination_class = CatalogPagination

    @cached_property
    def pricing_percentage(self):
        return global_percentage()

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["global_percentage"] = self.pricing_percentage
        return context

    def get_serializer_class(self):
        return ProductDetailSerializer if self.action == "retrieve" else ProductListSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Product.objects.none()
        params = ProductFilterSerializer(data=self.request.query_params)
        params.is_valid(raise_exception=True)
        p = params.validated_data
        market = _by_id_or_slug(Market, p["market"])
        if market is None or not market.is_active:
            raise NotFound("Mercado no encontrado o inactivo.")

        selection_queryset = (
            MarketProductSelection.objects.filter(
                market=market,
                offer__is_active=True,
                offer__store__status=Store.Status.ACTIVE,
                offer__store__market=market,
            )
            .select_related("offer__store", "offer__inventory")
            .prefetch_related("offer__unit_prices__product_unit__sale_unit")
        )
        qs = (
            Product.objects.filter(
                status=Product.Status.ACTIVE,
                market_selections__market=market,
                market_selections__offer__is_active=True,
                market_selections__offer__store__status=Store.Status.ACTIVE,
                market_selections__offer__store__market=market,
            )
            .select_related("category")
            .prefetch_related(
                Prefetch(
                    "market_selections",
                    queryset=selection_queryset,
                    to_attr="requested_market_selections",
                )
            )
            .annotate(
                min_unit_price=Min(
                    selling_price_expression(self.pricing_percentage),
                    filter=Q(
                        market_selections__market=market,
                        market_selections__offer__unit_prices__is_active=True,
                        market_selections__offer__unit_prices__product_unit__is_active=True,
                    ),
                )
            )
        )
        if self.action != "list":
            return qs

        if p.get("min_price") is not None:
            qs = qs.filter(min_unit_price__gte=p["min_price"])
        if p.get("max_price") is not None:
            qs = qs.filter(min_unit_price__lte=p["max_price"])
        if p.get("in_stock"):
            qs = qs.filter(
                market_selections__offer__inventory__stock_on_hand__gt=F(
                    "market_selections__offer__inventory__reserved"
                )
            )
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
