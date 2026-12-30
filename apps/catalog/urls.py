from django.urls import path
from rest_framework.routers import SimpleRouter

from . import supplier_views, views

router = SimpleRouter()
router.register("markets", views.MarketViewSet, basename="market")
router.register("categories", views.CategoryViewSet, basename="category")
router.register("stores", views.StoreViewSet, basename="store")
router.register("products", views.ProductViewSet, basename="product")

supplier_router = SimpleRouter()
supplier_router.register("supplier/products", supplier_views.SupplierOfferViewSet, basename="supplier-product")

urlpatterns = [
    path("supplier/me/", supplier_views.SupplierMeView.as_view(), name="supplier-me"),
    path("supplier/products/import-csv/", supplier_views.SupplierCsvImportView.as_view(), name="supplier-import-csv"),
    *router.urls,
    *supplier_router.urls,
]
