import io

import pytest
from django.contrib import admin as django_admin
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from apps.catalog.models import Offer, Product, Store
from apps.inventory.models import Inventory, StockMovement
from apps.orders.models import Order
from apps.payments.models import PaymentAttempt

from . import factories
from .flows import full_order, send_webhook

pytestmark = pytest.mark.django_db


@pytest.fixture
def superuser():
    return factories.User.objects.create_superuser("root@example.com", "Str0ng-pass-123")


@pytest.fixture
def admin_client(superuser):
    c = Client()
    c.force_login(superuser)
    return c


@pytest.fixture
def operator():
    call_command("setup_roles", verbosity=0)
    u = factories.make_user(is_staff=True)
    u.groups.add(Group.objects.get(name="Operator"))
    return u


def test_every_registered_model_changelist_and_add_page_loads(admin_client):
    factories.make_own_offer()
    for model, model_admin in django_admin.site._registry.items():
        opts = model._meta
        url = reverse(f"admin:{opts.app_label}_{opts.model_name}_changelist")
        assert admin_client.get(url).status_code == 200, url
        if model_admin.has_add_permission(type("R", (), {"user": factories.User.objects.get(is_superuser=True)})()):
            assert admin_client.get(reverse(f"admin:{opts.app_label}_{opts.model_name}_add")).status_code == 200, opts


def test_admin_requires_login():
    r = Client().get("/admin/")
    assert r.status_code == 302 and "/admin/login/" in r["Location"]


def test_operator_has_explicit_permissions_only(operator):
    c = Client()
    c.force_login(operator)
    assert c.get(reverse("admin:catalog_product_changelist")).status_code == 200
    assert c.get(reverse("admin:catalog_product_add")).status_code == 200
    product = factories.make_own_offer().product
    assert c.post(reverse("admin:catalog_product_delete", args=[product.pk]), {"post": "yes"}).status_code == 403
    assert c.get(reverse("admin:accounts_user_add")).status_code == 403
    assert c.get(reverse("admin:accounts_user_changelist")).status_code == 200  # solo lectura
    assert c.get(reverse("admin:payments_paymentattempt_changelist")).status_code == 200
    assert c.get(reverse("admin:common_auditlog_changelist")).status_code == 403
    assert c.get(reverse("admin:catalog_pricingsettings_changelist")).status_code == 403


def test_admin_can_change_global_markup_but_not_add_or_delete_settings(admin_client):
    from apps.catalog.models import PricingSettings

    url = reverse("admin:catalog_pricingsettings_change", args=[1])
    assert admin_client.post(url, {"global_percentage": "12.50", "_save": "Save"}).status_code == 302
    assert PricingSettings.objects.get(pk=1).global_percentage == 12.5
    assert admin_client.get(reverse("admin:catalog_pricingsettings_add")).status_code == 403
    assert admin_client.post(reverse("admin:catalog_pricingsettings_delete", args=[1]), {"post": "yes"}).status_code == 403


def csv_file(text, name="products.csv"):
    return SimpleUploadedFile(name, text.encode(), content_type="text/csv")


def test_csv_import_creates_products_prices_and_stock_for_the_chosen_supplier(admin_client):
    store = factories.make_store()
    cat = factories.make_category("Miel")
    data = f"sku,name,price,stock,category_slug,brand\nM-1,Miel 250 g,5.50,10,{cat.slug},Andino\nM-2,Miel 500 g,9.90,4,,\n"
    r = admin_client.post(
        reverse("admin:catalog_product_import_csv"), {"store": store.pk, "file": csv_file(data)}
    )
    assert r.status_code == 200
    assert Offer.objects.filter(store=store).count() == 2
    offer = Offer.objects.get(store=store, supplier_sku="M-1")
    unit_price = offer.unit_prices.get()
    assert unit_price.price == 5.50 and offer.inventory.stock_on_hand == 10
    # Reimportar con el mismo sku actualiza precio (con historial) y ajusta stock (con movimiento)
    admin_client.post(
        reverse("admin:catalog_product_import_csv"),
        {"store": store.pk, "file": csv_file("sku,name,price,stock\nM-1,Miel 250 g,6.00,12\n")},
    )
    unit_price.refresh_from_db()
    offer.refresh_from_db()
    # 2 entradas: la fijación inicial del precio (csv crea la oferta) + la actualización del reimport.
    assert unit_price.price == 6 and unit_price.price_history.count() == 2 and offer.inventory.stock_on_hand == 12
    assert StockMovement.objects.filter(inventory__offer=offer).count() == 2


def test_csv_import_reports_errors_and_applies_nothing(admin_client):
    store = factories.make_store()
    data = "name,price\nOK,1.00\n,abc\n"
    r = admin_client.post(reverse("admin:catalog_product_import_csv"), {"store": store.pk, "file": csv_file(data)})
    assert r.status_code == 200
    report = r.context["report"]
    cols = {(e["row"], e["column"]) for e in report.errors}
    assert (3, "name") in cols and (3, "price") in cols
    assert Product.objects.count() == 0  # todo o nada


@pytest.mark.parametrize(
    "upload",
    [
        SimpleUploadedFile("x.exe", b"name,price\n", content_type="text/csv"),
        SimpleUploadedFile("x.csv", b"\xff\xfe\x00", content_type="text/csv"),
        SimpleUploadedFile("x.csv", b"a" * (2 * 1024 * 1024 + 1), content_type="text/csv"),
        SimpleUploadedFile("x.csv", b"name,price,evil\na,1,x\n", content_type="text/csv"),
        SimpleUploadedFile("x.csv", b"name\na\n", content_type="text/csv"),
    ],
)
def test_csv_import_rejects_bad_files(admin_client, upload):
    store = factories.make_store()
    r = admin_client.post(reverse("admin:catalog_product_import_csv"), {"store": store.pk, "file": upload})
    assert r.status_code == 200
    assert Product.objects.count() == 0
    assert r.context["form"].errors or r.context["report"].errors


def test_inventory_changes_only_through_adjustment_with_movement(admin_client):
    offer = factories.make_own_offer(stock=5)
    inv = Inventory.objects.get(offer=offer)
    url = reverse("admin:inventory_inventory_change", args=[inv.pk])
    page = admin_client.get(url)
    assert page.status_code == 200
    r = admin_client.post(url, {"adjustment": "7", "reason": "recibido", "movements-TOTAL_FORMS": 0, "movements-INITIAL_FORMS": 0})
    assert r.status_code == 302
    inv.refresh_from_db()
    assert inv.stock_on_hand == 12
    assert inv.movements.filter(movement_type="ADJUST", quantity=7, reason="recibido").exists()
    # No se puede dejar el stock bajo lo reservado ni editar stock_on_hand directamente
    admin_client.post(url, {"stock_on_hand": 999, "adjustment": "0", "movements-TOTAL_FORMS": 0, "movements-INITIAL_FORMS": 0})
    inv.refresh_from_db()
    assert inv.stock_on_hand == 12


def test_payment_and_snapshot_data_are_read_only_in_admin(admin_client, user, auth_client, address):
    offer = factories.make_own_offer(stock=5)
    order, attempt = full_order(auth_client, offer, address)
    pay_url = reverse("admin:payments_paymentattempt_change", args=[attempt["id"]])
    assert admin_client.get(pay_url).status_code == 200
    assert admin_client.post(pay_url, {"status": "SUCCEEDED"}).status_code == 403
    order_url = reverse("admin:orders_order_change", args=[order["id"]])
    assert admin_client.get(order_url).status_code == 200
    admin_client.post(order_url, {"status": "DELIVERED", "total": "0.01"})
    o = Order.objects.get(pk=order["id"])
    assert o.status == "PENDING_PAYMENT" and str(o.total) == order["total"]
    assert PaymentAttempt.objects.get().status == "PENDING"


def test_order_admin_actions_go_through_services(admin_client, auth_client, address):
    offer = factories.make_own_offer(stock=5)
    order, attempt = full_order(auth_client, offer, address, qty=2)
    send_webhook(attempt["reference"], amount=attempt["amount"])
    r = admin_client.post(
        reverse("admin:orders_order_changelist"),
        {"action": "cancel_orders", "_selected_action": [order["id"]]},
        follow=True,
    )
    assert r.status_code == 200
    o = Order.objects.get(pk=order["id"])
    assert o.status == "CANCELLED" and o.refund_status == "PENDING"
    assert Inventory.objects.get(offer=offer).stock_on_hand == 5
    assert o.history.last().actor is not None  # actor registrado


def test_bootstrap_admin_generates_random_password(monkeypatch):
    monkeypatch.delenv("DJANGO_SUPERUSER_PASSWORD", raising=False)
    out = io.StringIO()
    call_command("bootstrap_admin", email="boss@example.com", stdout=out)
    assert "Contraseña generada" in out.getvalue()
    user = factories.User.objects.get(email="boss@example.com")
    assert user.is_superuser and user.has_usable_password()


def test_seed_demo_is_idempotent_and_blocked_outside_debug(settings):
    out = io.StringIO()
    call_command("seed_demo", force=True, stdout=out)
    call_command("seed_demo", force=True, stdout=io.StringIO())
    assert Store.objects.count() == 2
    assert Product.objects.count() == 5  # "Arroz Diana" es compartido por los 2 proveedores
    assert Offer.objects.count() == 6
    assert Group.objects.filter(name__in=["Operator", "Administrator", "Courier"]).count() == 3
    settings.DEBUG = False
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command("seed_demo")
