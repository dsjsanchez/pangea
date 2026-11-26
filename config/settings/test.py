from decimal import Decimal

from .local import *  # noqa: F403

DATABASES["default"]["CONN_MAX_AGE"] = 0  # noqa: F405
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
CELERY_BROKER_URL = "memory://"
STORAGES["default"] = {"BACKEND": "django.core.files.storage.InMemoryStorage"}  # noqa: F405
STORAGES["staticfiles"] = {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}  # noqa: F405
LOG_LEVEL = "WARNING"

REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"].update(  # noqa: F405
    {
        "anon": "100000/min",
        "user": "100000/min",
        "login": "100000/min",
        "checkout": "100000/min",
        "register": "100000/min",
        "password_reset": "100000/min",
        "payments": "100000/min",
        "webhook": "100000/min",
    }
)
PAYMENT_FAKE_ENABLED = True
PAYMENT_FAKE_WEBHOOK_SECRET = "test-secret"
QUOTE_TTL_SECONDS = 600
PAYMENT_WINDOW_MINUTES = 30
DEFAULT_TAX_RATE = Decimal("0.10")
DELIVERY_FIXED_FEE = Decimal("2.00")
EXTERNAL_ITEMS_POLICY = "NOTICE"
CATALOG_COUNT_CACHE_SECONDS = 0
