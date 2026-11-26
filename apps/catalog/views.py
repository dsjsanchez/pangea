from django.db.models import Min, OuterRef, Q, Subquery
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny

from .models import Category, Offer, Product, Store
from .pagination import CatalogPagination
from .querysets import offer_filter_q
from .serializers import (
    CategorySerializer,
    OfferSerializer,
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
    queryset = Product.objects.none()
    pagination_class = CatalogPagination

    def get_serializer_class(self):
        return ProductDetailSerializer if self.action == "retrieve" else ProductListSerializer

    def get_queryset(self):
        base = Product.objects.filter(status=Product.Status.ACTIVE).select_related("category")
        if self.action != "list":
            matching = Offer.objects.visible().filter(product=OuterRef("pk"))
            return base.annotate(
                min_price=Subquery(
                    matching.order_by().values("product").annotate(m=Min("price")).values("m")[:1]
                )
            )
        params = ProductFilterSerializer(data=self.request.query_params)
        params.is_valid(raise_exception=True)
        p = params.validated_data

        store = None
        if "store" in p:
            store = _by_id_or_slug(Store, p["store"])
            if store is None:
                return base.none()
        offer_q = offer_filter_q(
            store=store,
            min_price=p.get("min_price"),
            max_price=p.get("max_price"),
            availability=p.get("availability"),
        )
        listed = Offer.objects.listed().filter(offer_q)
        if p.get("ordering") in ("price", "-price") and "availability" not in p:
            # Ordenar por precio exige el mínimo de todos los productos: una agregación con join (una pasada)
            # es ~5x más barata que una subconsulta correlacionada por producto.
            agg_q = Q(offers__store__status="ACTIVE")
            if store is not None:
                agg_q &= Q(offers__store_id=store.pk)
            if p.get("min_price") is not None:
                agg_q &= Q(offers__price__gte=p["min_price"])
            if p.get("max_price") is not None:
                agg_q &= Q(offers__price__lte=p["max_price"])
            qs = base.annotate(min_price=Min("offers__price", filter=agg_q)).filter(min_price__isnull=False)
        else:
            # Semi-join (una pasada sobre ofertas) en vez de una subconsulta correlacionada por producto.
            qs = base.filter(pk__in=listed.values("product_id")).annotate(
                min_price=Subquery(
                    listed.filter(product=OuterRef("pk")).order_by().values("product").annotate(m=Min("price")).values("m")[:1]
                )
            )

        if "category" in p:
            category = _by_id_or_slug(Category, p["category"])
            if category is None:
                return base.none()
            qs = qs.filter(Q(category_id=category.pk) | Q(category__parent_id=category.pk))
        for term in p.get("search", "").split()[:5]:
            qs = qs.filter(Q(name__icontains=term) | Q(brand__icontains=term) | Q(internal_sku__iexact=term) | Q(barcode=term))

        ordering = {
            "name": ["name"],
            "-name": ["-name"],
            "price": ["min_price"],
            "-price": ["-min_price"],
            "newest": ["-created_at"],
        }[p.get("ordering", "name")]
        return qs.order_by(*ordering, "id")  # id garantiza orden estable

    @extend_schema(parameters=[ProductFilterSerializer])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(responses=OfferSerializer(many=True))
    @action(detail=True, methods=["get"], url_path="offers")
    def offers(self, request, pk=None):
        product = self.get_object()
        qs = (
            Offer.objects.visible()
            .filter(product=product)
            .select_related("store")
            .order_by("price", "id")
        )
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(OfferSerializer(page, many=True, context={"request": request}).data)
