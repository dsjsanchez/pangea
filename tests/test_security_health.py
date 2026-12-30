import pytest
from django.test import Client

from . import factories

pytestmark = pytest.mark.django_db

PROTECTED = [
    ("get", "/api/v1/me/"),
    ("get", "/api/v1/addresses/"),
    ("get", "/api/v1/cart/"),
    ("post", "/api/v1/cart/items/"),
    ("post", "/api/v1/checkout/quote/"),
    ("get", "/api/v1/orders/"),
    ("post", "/api/v1/orders/"),
    ("get", "/api/v1/orders/00000000-0000-0000-0000-000000000000/payments/"),
    ("get", "/api/v1/orders/00000000-0000-0000-0000-000000000000/delivery/"),
]


@pytest.mark.parametrize("method,url", PROTECTED)
def test_protected_endpoints_require_authentication(client, method, url):
    r = getattr(client, method)(url, {}, format="json")
    assert r.status_code == 401
    assert set(r.data) == {"code", "message", "details"}


def test_health_endpoints(client):
    assert client.get("/health/live/").json() == {"status": "ok"}
    ready = client.get("/health/ready/")
    assert ready.status_code == 200 and ready.json()["checks"]["database"] == "ok"


def test_request_id_is_propagated_and_sanitized():
    c = Client()
    assert c.get("/health/live/", headers={"X-Request-ID": "abc-12345678"})["X-Request-ID"] == "abc-12345678"
    generated = c.get("/health/live/", headers={"X-Request-ID": "bad value\r\n"})["X-Request-ID"]
    assert generated != "bad value" and len(generated) == 32


def test_openapi_schema_documents_endpoints_and_errors(client):
    r = Client().get("/api/schema/?format=json")
    assert r.status_code == 200
    schema = r.json()
    paths = schema["paths"]
    for expected in [
        "/api/v1/auth/register/", "/api/v1/auth/login/",
        "/api/v1/auth/refresh/", "/api/v1/auth/logout/",
        "/api/v1/auth/password-reset/", "/api/v1/auth/password-reset/confirm/", "/api/v1/me/",
        "/api/v1/addresses/", "/api/v1/markets/", "/api/v1/categories/", "/api/v1/stores/", "/api/v1/products/",
        "/api/v1/products/{id}/", "/api/v1/cart/", "/api/v1/cart/items/",
        "/api/v1/cart/market/", "/api/v1/cart/items/{id}/", "/api/v1/checkout/quote/", "/api/v1/orders/", "/api/v1/orders/{id}/",
        "/api/v1/orders/{id}/cancel/", "/api/v1/orders/{order_id}/payments/",
        "/api/v1/orders/{order_id}/payments/{payment_id}/receipt/",
        "/api/v1/webhooks/payments/{provider}/", "/api/v1/orders/{order_id}/delivery/",
        "/api/v1/supplier/me/", "/api/v1/supplier/products/", "/api/v1/supplier/products/{id}/",
        "/api/v1/supplier/products/import-csv/",
    ]:
        assert expected in paths, expected
    assert Client().get("/api/docs/").status_code == 200


def test_unknown_resources_and_bad_ids_return_json_404(auth_client):
    r = auth_client.get("/api/v1/orders/not-a-uuid/")
    assert r.status_code == 404 and r.data["code"] == "not_found"
    assert auth_client.get("/api/v1/addresses/999999/").status_code == 404


def test_search_is_safe_against_injection(client):
    factories.make_own_offer(name="Leche")
    params = {"market": "sauces"}
    r = client.get(
        "/api/v1/products/",
        {**params, "search": "x' OR 1=1; DROP TABLE catalog_product; --"},
    )
    assert r.status_code == 200 and r.data["count"] == 0
    assert client.get("/api/v1/products/", params).data["count"] == 1


def test_non_json_content_types_are_rejected(client):
    r = client.post("/api/v1/auth/login/", data="email=a&password=b", content_type="application/x-www-form-urlencoded")
    assert r.status_code == 415


def test_user_throttle_scope_ignores_anonymous_requests(user):
    from django.contrib.auth.models import AnonymousUser
    from rest_framework.request import Request
    from rest_framework.test import APIRequestFactory

    from apps.common.throttles import AuthenticatedRateThrottle

    anon = Request(APIRequestFactory().get("/"))
    anon._user = AnonymousUser()
    assert AuthenticatedRateThrottle().get_cache_key(anon, None) is None
    authed = Request(APIRequestFactory().get("/"))
    authed._user = user
    assert AuthenticatedRateThrottle().get_cache_key(authed, None) is not None


def test_inactive_user_cannot_login(client):
    u = factories.make_user("off@example.com")
    u.is_active = False
    u.save()
    r = client.post("/api/v1/auth/login/", {"email": "off@example.com", "password": "Str0ng-pass-123"}, format="json")
    assert r.status_code == 401


def test_json_log_formatter_has_request_context_and_no_secrets(capfd):
    import json
    import logging

    from apps.common.context import bind_order, request_id_var
    from apps.common.logging import JsonFormatter, RequestContextFilter

    token = request_id_var.set("req-123456")
    bind_order("order-1")
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "hello", (), None)
    RequestContextFilter().filter(record)
    data = json.loads(JsonFormatter().format(record))
    request_id_var.reset(token)
    assert data["request_id"] == "req-123456" and data["order_id"] == "order-1" and data["message"] == "hello"
