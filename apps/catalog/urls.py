from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("categories", views.CategoryViewSet, basename="category")
router.register("stores", views.StoreViewSet, basename="store")
router.register("products", views.ProductViewSet, basename="product")

urlpatterns = router.urls
