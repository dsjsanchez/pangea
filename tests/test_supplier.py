
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse

from apps.catalog.models import Offer, Product

from . import factories
from .conftest import client_for

pytestmark = pytest.mark.django_db
PASSWORD = "Str0ng-pass-123"


def test_register_supplier_creates_user_store_and_tokens(client):
    r = client.post(
        "/api/v1/auth/register-supplier/",
        {"email": "proveedor@example.com", "password": PASSWORD, "store_name": "Mi Tienda"},
        format="json",
    )
    assert r.status_code == 201
    assert r.data["store"]["name"] == "Mi Tienda"
    assert r.data["access"] and r.data["refresh"]
    user = factories.User.objects.get(email="proveedor@example.com")
    assert user.store.name == "Mi Tienda"


def test_register_supplier_rejects_duplicate_store_name(client):
    factories.make_store()
    existing_name = factories.make_store().name
    r = client.post(
        "/api/v1/auth/register-supplier/",
        {"email": "otro@example.com", "password": PASSWORD, "store_name": existing_name},
        format="json",
    )
    assert r.status_code == 400 and "store_name" in r.data["details"]


def test_non_supplier_cannot_use_supplier_endpoints(auth_client):
    assert auth_client.get("/api/v1/supplier/me/").status_code == 403
    assert auth_client.get("/api/v1/supplier/products/").status_code == 403


@pytest.fixture
def supplier_client():
    user = factories.make_user()
    factories.make_store(owner=user)
    return client_for(user)


def test_supplier_sees_own_store(supplier_client):
    r = supplier_client.get("/api/v1/supplier/me/")
    assert r.status_code == 200 and r.data["status"] == "ACTIVE"


def test_supplier_creates_lists_and_updates_own_offer(supplier_client):
    r = supplier_client.post(
        "/api/v1/supplier/products/",
        {"name": "Aceite de oliva 500 ml", "brand": "Andino", "price": "8.50", "stock": 12},
        format="json",
    )
    assert r.status_code == 201
    offer_id = r.data["id"]
    assert r.data["stock"] == 12 and r.data["is_provisional"] is True and r.data["is_selected"] is False

    listing = supplier_client.get("/api/v1/supplier/products/")
    assert listing.data["count"] == 1

    updated = supplier_client.patch(f"/api/v1/supplier/products/{offer_id}/", {"price": "9.00", "stock": 20}, format="json")
    assert updated.status_code == 200 and updated.data["price"] == "9.00" and updated.data["stock"] == 20
    assert Offer.objects.get(pk=offer_id).price == 9


def test_supplier_cannot_see_or_edit_another_suppliers_offer():
    user_a, user_b = factories.make_user(), factories.make_user()
    factories.make_store(owner=user_a)
    store_b = factories.make_store(owner=user_b)
    offer = factories.make_external_offer(store=store_b)

    a = client_for(user_a)
    assert a.get("/api/v1/supplier/products/").data["count"] == 0
    assert a.patch(f"/api/v1/supplier/products/{offer.pk}/", {"price": "1.00"}, format="json").status_code == 404


def test_deactivating_the_selected_offer_unselects_it(supplier_client):
    r = supplier_client.post(
        "/api/v1/supplier/products/", {"name": "Sal fina 1 kg", "price": "1.00", "stock": 5}, format="json"
    )
    product = Offer.objects.get(pk=r.data["id"]).product
    from apps.catalog.services import select_offer_for_product

    select_offer_for_product(product, Offer.objects.get(pk=r.data["id"]))

    supplier_client.patch(f"/api/v1/supplier/products/{r.data['id']}/", {"is_active": False}, format="json")
    product.refresh_from_db()
    assert product.selected_offer_id is None


def test_supplier_csv_import_creates_many_products(supplier_client):
    csv_body = "name,price,stock\nFideos 400 g,0.95,10\nAzúcar 1 kg,1.10,20\n"
    upload = SimpleUploadedFile("productos.csv", csv_body.encode(), content_type="text/csv")
    r = supplier_client.post("/api/v1/supplier/products/import-csv/", {"file": upload}, format="multipart")
    assert r.status_code == 200 and r.data["created"] == 2
    assert Product.objects.count() == 2


def test_supplier_csv_import_rejects_bad_rows_without_applying_anything(supplier_client):
    csv_body = "name,price,stock\nOK,1.00,1\n,abc,-3\n"
    upload = SimpleUploadedFile("productos.csv", csv_body.encode(), content_type="text/csv")
    r = supplier_client.post("/api/v1/supplier/products/import-csv/", {"file": upload}, format="multipart")
    assert r.status_code == 400
    assert Product.objects.count() == 0


# --- Curaduría del administrador --------------------------------------------------
@pytest.fixture
def admin_client():
    superuser = factories.User.objects.create_superuser("root@example.com", PASSWORD)
    c = Client()
    c.force_login(superuser)
    return c


def test_admin_can_pick_which_offer_customers_see(admin_client):
    offer_a = factories.make_external_offer(price="5.00")
    offer_b = factories.make_external_offer(product=offer_a.product, price="4.50")
    product = offer_a.product
    assert product.selected_offer_id is None

    url = reverse("admin:catalog_product_change", args=[product.pk])
    assert admin_client.get(url).status_code == 200
    r = admin_client.post(
        url,
        {
            "name": product.name, "status": "ACTIVE", "selected_offer": offer_b.pk,
            "offers-TOTAL_FORMS": 0, "offers-INITIAL_FORMS": 0,
        },
        follow=True,
    )
    assert r.status_code == 200
    product.refresh_from_db()
    assert product.selected_offer_id == offer_b.pk and product.is_provisional is False
    body = Client().get("/api/v1/products/").data["results"][0]
    assert body["price"] == "4.50" and body["provider_name"] == offer_b.store.name


def test_admin_can_merge_duplicate_product_by_reassigning_offer(admin_client):
    canonical = factories.make_own_offer(name="Arroz Diana 1kg", price="1.80").product
    duplicate = factories.make_external_offer(price="1.65")  # otro proveedor creó un producto "duplicado"

    url = reverse("admin:catalog_offer_change", args=[duplicate.pk])
    r = admin_client.post(
        url,
        {
            "product": canonical.pk, "store": duplicate.store_id, "supplier_sku": "", "price": "1.65",
            "is_active": "on", "price_history-TOTAL_FORMS": 0, "price_history-INITIAL_FORMS": 0,
        },
        follow=True,
    )
    assert r.status_code == 200
    duplicate.refresh_from_db()
    assert duplicate.product_id == canonical.pk
    assert canonical.offers.count() == 2
