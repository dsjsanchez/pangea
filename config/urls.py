from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAdminUser

from apps.common import views as common_views

handler500 = "apps.common.views.server_error"

if getattr(settings, "API_DOCS_PUBLIC", True):
    docs_kwargs = {"permission_classes": [AllowAny], "authentication_classes": []}
else:  # producción: solo staff autenticado por sesión
    docs_kwargs = {"permission_classes": [IsAdminUser], "authentication_classes": [SessionAuthentication]}

api_v1 = [
    path("", include("apps.accounts.urls")),
    path("", include("apps.catalog.urls")),
    path("", include("apps.carts.urls")),
    path("", include("apps.orders.urls")),
    path("", include("apps.payments.urls")),
    path("", include("apps.delivery.urls")),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/live/", common_views.live, name="health-live"),
    path("health/ready/", common_views.ready, name="health-ready"),
    path("api/schema/", SpectacularAPIView.as_view(**docs_kwargs), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema", **docs_kwargs), name="swagger-ui"),
    path("api/v1/", include(api_v1)),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
