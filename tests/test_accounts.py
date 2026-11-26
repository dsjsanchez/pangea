import pytest
from django.core import mail
from django.test import override_settings

from apps.accounts.models import Address, User

from . import factories
from .conftest import client_for

pytestmark = pytest.mark.django_db
PASSWORD = "Str0ng-pass-123"


def test_register_returns_tokens_and_normalizes_email(client):
    r = client.post(
        "/api/v1/auth/register/",
        {"email": "  Ana@Example.COM ", "password": PASSWORD, "first_name": "Ana"},
        format="json",
    )
    assert r.status_code == 201
    assert r.data["user"]["email"] == "ana@example.com"
    assert r.data["access"] and r.data["refresh"]
    assert User.objects.get().check_password(PASSWORD)


def test_register_rejects_duplicate_email_case_insensitive(client):
    factories.make_user("ana@example.com")
    r = client.post("/api/v1/auth/register/", {"email": "ANA@example.com", "password": PASSWORD}, format="json")
    assert r.status_code == 400
    assert r.data["code"] == "validation_error"
    assert "email" in r.data["details"]


def test_register_rejects_weak_password(client):
    r = client.post("/api/v1/auth/register/", {"email": "a@example.com", "password": "123"}, format="json")
    assert r.status_code == 400
    assert "password" in r.data["details"]


def test_login_refresh_rotation_and_logout_revocation(client):
    factories.make_user("ana@example.com")
    login = client.post("/api/v1/auth/login/", {"email": "ana@example.com", "password": PASSWORD}, format="json")
    assert login.status_code == 200
    refresh = login.data["refresh"]

    rotated = client.post("/api/v1/auth/refresh/", {"refresh": refresh}, format="json")
    assert rotated.status_code == 200
    assert rotated.data["refresh"] != refresh
    # El refresh anterior queda revocado tras la rotación.
    reuse = client.post("/api/v1/auth/refresh/", {"refresh": refresh}, format="json")
    assert reuse.status_code == 401

    out = client.post("/api/v1/auth/logout/", {"refresh": rotated.data["refresh"]}, format="json")
    assert out.status_code == 204
    again = client.post("/api/v1/auth/refresh/", {"refresh": rotated.data["refresh"]}, format="json")
    assert again.status_code == 401


def test_login_wrong_password_uses_consistent_error_format(client):
    factories.make_user("ana@example.com")
    r = client.post("/api/v1/auth/login/", {"email": "ana@example.com", "password": "bad"}, format="json")
    assert r.status_code == 401
    assert set(r.data) == {"code", "message", "details"}


def test_login_is_rate_limited(client):
    factories.make_user("ana@example.com")
    rates = {"login": "3/min"}
    from django.conf import settings

    with override_settings(
        REST_FRAMEWORK={**settings.REST_FRAMEWORK,
                        "DEFAULT_THROTTLE_RATES": {**settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], **rates}}
    ):
        codes = [
            client.post("/api/v1/auth/login/", {"email": "ana@example.com", "password": "bad"}, format="json").status_code
            for _ in range(5)
        ]
    assert codes[:3] == [401, 401, 401]
    assert codes[3] == 429


def test_me_requires_auth_and_patch_updates_profile(client, user):
    assert client.get("/api/v1/me/").status_code == 401
    c = client_for(user)
    r = c.patch("/api/v1/me/", {"first_name": "Luis", "email": "hacker@example.com"}, format="json")
    assert r.status_code == 200
    user.refresh_from_db()
    assert user.first_name == "Luis"
    assert user.email != "hacker@example.com"  # el email no es editable


def test_addresses_are_isolated_per_owner():
    a, b = factories.make_user(), factories.make_user()
    addr = factories.make_address(a)
    ca, cb = client_for(a), client_for(b)
    assert ca.get(f"/api/v1/addresses/{addr.pk}/").status_code == 200
    assert cb.get(f"/api/v1/addresses/{addr.pk}/").status_code == 404
    assert cb.patch(f"/api/v1/addresses/{addr.pk}/", {"city": "X"}, format="json").status_code == 404
    assert cb.delete(f"/api/v1/addresses/{addr.pk}/").status_code == 404
    assert cb.get("/api/v1/addresses/").data["count"] == 0


def test_address_crud_and_coordinate_validation(user):
    c = client_for(user)
    r = c.post("/api/v1/addresses/", {"address_line": "Calle 1", "city": "Quito", "user": 999}, format="json")
    assert r.status_code == 201
    assert Address.objects.get(pk=r.data["id"]).user == user  # no se confía en el owner enviado
    bad = c.post(
        "/api/v1/addresses/", {"address_line": "Calle 2", "city": "Quito", "latitude": "-0.18"}, format="json"
    )
    assert bad.status_code == 400
    out_of_range = c.post(
        "/api/v1/addresses/",
        {"address_line": "Calle 3", "city": "Quito", "latitude": "123", "longitude": "-78.5"},
        format="json",
    )
    assert out_of_range.status_code == 400


def test_password_reset_flow(client):
    u = factories.make_user("ana@example.com")
    assert client.post("/api/v1/auth/password-reset/", {"email": "ana@example.com"}, format="json").status_code == 202
    assert client.post("/api/v1/auth/password-reset/", {"email": "nadie@example.com"}, format="json").status_code == 202
    assert len(mail.outbox) == 1  # no se revela si el email existe

    import re

    link = re.search(r"uid=([^&\s]+)&token=([^\s]+)", mail.outbox[0].body)
    uid, token = link.group(1), link.group(2)
    bad = client.post(
        "/api/v1/auth/password-reset/confirm/", {"uid": uid, "token": "wrong", "new_password": "N3w-secret-pass"}, format="json"
    )
    assert bad.status_code == 400
    ok = client.post(
        "/api/v1/auth/password-reset/confirm/", {"uid": uid, "token": token, "new_password": "N3w-secret-pass"}, format="json"
    )
    assert ok.status_code == 204
    u.refresh_from_db()
    assert u.check_password("N3w-secret-pass")
    replay = client.post(
        "/api/v1/auth/password-reset/confirm/", {"uid": uid, "token": token, "new_password": "An0ther-pass-99"}, format="json"
    )
    assert replay.status_code == 400  # el token es de un solo uso
