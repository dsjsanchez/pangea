from django.conf import settings
from rest_framework.throttling import ScopedRateThrottle, UserRateThrottle


class AuthenticatedRateThrottle(UserRateThrottle):
    """UserRateThrottle de DRF también limita a anónimos (por IP) con el ámbito 'user'; aquí solo autenticados."""

    def get_cache_key(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return None
        return super().get_cache_key(request, view)


class SettingsScopedRateThrottle(ScopedRateThrottle):
    """Lee las tasas de settings en cada petición (permite override_settings en pruebas)."""

    def get_rate(self):
        return settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"].get(self.scope)
