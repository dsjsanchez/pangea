from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.carts.models import Cart
from apps.catalog.models import OfferUnitPrice, PricingSettings, Product
from apps.inventory.models import Inventory
from apps.orders.models import Order, Quote

from . import factories
from .conftest import client_for
from .flows import add_to_cart, get_quote, place_order

pytestmark = pytest.mark.django_db


def _reprice(offer, new_price):
    OfferUnitPrice.objects.filter(offer=offer, product_unit=offer.default_unit).update(price=Decimal(new_price))


def test_cart_requires_auth(client):
    assert client.get("/api/v1/cart/").status_code == 401


def test_add_item_merges_lines_and_uses_server_price(user, auth_client):
    offer = factories.make_own_offer(price="10.00", stock=10)
    r = auth_client.post(
        "/api/v1/cart/items/",
        {
            "market_id": offer.default_market_id,
            "offer_id": offer.pk,
            "product_unit_id": offer.default_unit.pk,
            "quantity": 2,
            "price": "0.01",
        },
        format="json",
    )
    assert r.status_code == 201
    add_to_cart(auth_client, offer, 3)
    cart = auth_client.get("/api/v1/cart/").data
    assert len(cart["items"]) == 1  # una línea por oferta+unidad
    assert cart["items"][0]["quantity"] == 5
    assert cart["items"][0]["unit_price"] == "10.00"
    assert cart["subtotal"] == "50.00"
    assert cart["market_id"] == offer.default_market_id


def test_cart_validations(auth_client):
    own = factories.make_own_offer(stock=2)
    gone = factories.make_own_offer(stock=0)
    assert add_to_cart(auth_client, own, 3).status_code == 409  # stock
    assert add_to_cart(auth_client, gone, 1).status_code == 400  # no disponible
    assert auth_client.post(
        "/api/v1/cart/items/",
        {
            "market_id": own.default_market_id,
            "offer_id": own.pk,
            "product_unit_id": own.default_unit.pk,
            "quantity": 0,
        },
        format="json",
    ).status_code == 400
    assert auth_client.post(
        "/api/v1/cart/items/",
        {
            "market_id": own.default_market_id,
            "offer_id": 999999,
            "product_unit_id": own.default_unit.pk,
            "quantity": 1,
        },
        format="json",
    ).status_code == 400
    assert add_to_cart(auth_client, own, 1000).status_code == 400


def test_update_and_delete_item_only_for_owner(user, auth_client):
    offer = factories.make_own_offer(stock=5)
    item_id = add_to_cart(auth_client, offer, 1).data["items"][0]["id"]
    assert auth_client.patch(f"/api/v1/cart/items/{item_id}/", {"quantity": 4}, format="json").data["items"][0]["quantity"] == 4
    other = client_for(factories.make_user())
    assert other.patch(f"/api/v1/cart/items/{item_id}/", {"quantity": 1}, format="json").status_code == 404
    assert other.delete(f"/api/v1/cart/items/{item_id}/").status_code == 404
    assert auth_client.delete(f"/api/v1/cart/items/{item_id}/").data["items"] == []


def test_cart_cannot_switch_market_until_empty(auth_client):
    sauces = factories.make_market()
    montebello = factories.make_market("Montebello", "montebello")
    sauces_offer = factories.make_own_offer(name="Arroz", market=sauces)
    montebello_offer = factories.make_own_offer(name="Leche", market=montebello)

    assert auth_client.put("/api/v1/cart/market/", {"market_id": sauces.pk}, format="json").status_code == 200
    add_to_cart(auth_client, sauces_offer)
    blocked = auth_client.put("/api/v1/cart/market/", {"market_id": montebello.pk}, format="json")
    assert blocked.status_code == 409 and blocked.data["code"] == "cart_market_mismatch"

    item_id = auth_client.get("/api/v1/cart/").data["items"][0]["id"]
    auth_client.delete(f"/api/v1/cart/items/{item_id}/")
    switched = auth_client.put("/api/v1/cart/market/", {"market_id": montebello.pk}, format="json")
    assert switched.status_code == 200 and switched.data["market_id"] == montebello.pk
    assert add_to_cart(auth_client, montebello_offer).status_code == 201


def test_quote_calculates_taxes_and_delivery(auth_client, address):
    a = factories.make_own_offer(price="10.00", stock=5)
    b = factories.make_own_offer(price="1.50", stock=5)
    add_to_cart(auth_client, a, 2)
    add_to_cart(auth_client, b, 2)
    r = get_quote(auth_client, address)
    assert r.status_code == 201
    # test settings: IVA configurable 10 % y entrega fija 2.00
    assert r.data["subtotal"] == "23.00"
    assert r.data["tax_total"] == "2.30"
    assert r.data["delivery_fee"] == "2.00"
    assert r.data["total"] == "27.30"


def test_markup_applies_to_cart_quote_and_order_and_changes_invalidate_quote(auth_client, address):
    PricingSettings.objects.filter(pk=1).update(global_percentage="10")
    unit = factories.make_sale_unit(name="Caja", factor=12)
    offer = factories.make_own_offer(
        price="10.00", stock=50, sale_unit=unit, markup_type="FIXED", markup_value="0.25",
    )
    cart = add_to_cart(auth_client, offer, 2)
    assert cart.data["items"][0]["unit_price"] == "14.00"
    quote = get_quote(auth_client, address)
    assert quote.data["subtotal"] == "28.00"
    assert quote.data["tax_total"] == "2.80"

    PricingSettings.objects.filter(pk=1).update(global_percentage="20")
    stale = place_order(auth_client, quote.data["id"])
    assert stale.status_code == 409 and stale.data["code"] == "quote_outdated"
    assert stale.data["details"]["quote"]["subtotal"] == "30.00"
    order = place_order(auth_client, stale.data["details"]["quote"]["id"], "new-markup-order")
    assert order.status_code == 201
    Product.objects.filter(pk=offer.product_id).update(markup_value="9.00")
    detail = auth_client.get(f"/api/v1/orders/{order.data['id']}/").data
    assert detail["items"][0]["unit_price"] == "15.00"


def test_quote_empty_cart_and_foreign_address(auth_client, address):
    assert get_quote(auth_client, address).status_code == 400
    other = factories.make_address(factories.make_user())
    add_to_cart(auth_client, factories.make_own_offer(), 1)
    assert get_quote(auth_client, other).status_code == 404


def test_delivery_zone_fee_overrides_fixed_fee(auth_client, address):
    from apps.delivery.models import DeliveryZone

    DeliveryZone.objects.create(name="Quito", city="quito", fee=Decimal("3.50"))
    add_to_cart(auth_client, factories.make_own_offer(price="5.00"), 1)
    r = get_quote(auth_client, address)
    assert r.data["delivery_fee"] == "3.50" and r.data["delivery_zone"] == "Quito"


def test_create_order_reserves_stock_and_snapshots(user, auth_client, address):
    offer = factories.make_own_offer(price="10.00", stock=5)
    add_to_cart(auth_client, offer, 2)
    q = get_quote(auth_client, address)
    r = place_order(auth_client, q.data["id"])
    assert r.status_code == 201
    assert r.data["status"] == "PENDING_PAYMENT"
    assert r.data["total"] == q.data["total"]
    inv = Inventory.objects.get(offer=offer)
    assert (inv.stock_on_hand, inv.reserved) == (5, 2)
    assert Cart.objects.get(user=user, is_active=False)  # el carrito se cierra

    # Snapshots: cambios posteriores no alteran el pedido
    _reprice(offer, "99.00")
    address.city = "Cuenca"
    address.save()
    detail = auth_client.get(f"/api/v1/orders/{r.data['id']}/").data
    assert detail["items"][0]["unit_price"] == "10.00"
    assert detail["shipping"]["city"] == "Quito"
    assert detail["history"][0]["to_status"] == "PENDING_PAYMENT"


def test_idempotency_same_key_same_body_returns_existing_order(auth_client, address):
    add_to_cart(auth_client, factories.make_own_offer(stock=5), 1)
    q = get_quote(auth_client, address)
    first = place_order(auth_client, q.data["id"], "key-abcdef-1")
    second = place_order(auth_client, q.data["id"], "key-abcdef-1")
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.data["id"] == second.data["id"]
    assert Order.objects.count() == 1
    assert Inventory.objects.get().reserved == 1  # no se reserva dos veces


def test_idempotency_key_with_different_body_is_rejected(auth_client, address):
    add_to_cart(auth_client, factories.make_own_offer(stock=5), 1)
    q1 = get_quote(auth_client, address)
    place_order(auth_client, q1.data["id"], "key-abcdef-1")
    add_to_cart(auth_client, factories.make_own_offer(stock=5), 1)
    q2 = get_quote(auth_client, address)
    r = place_order(auth_client, q2.data["id"], "key-abcdef-1")
    assert r.status_code == 409 and r.data["code"] == "idempotency_conflict"


def test_idempotency_header_is_required(auth_client, address):
    add_to_cart(auth_client, factories.make_own_offer(stock=5), 1)
    q = get_quote(auth_client, address)
    r = auth_client.post("/api/v1/orders/", {"quote_id": q.data["id"]}, format="json")
    assert r.status_code == 400 and r.data["code"] == "idempotency_key_required"


def test_expired_quote_returns_409_with_new_quote(auth_client, address):
    add_to_cart(auth_client, factories.make_own_offer(stock=5), 1)
    q = get_quote(auth_client, address)
    Quote.objects.filter(pk=q.data["id"]).update(expires_at=timezone.now() - timedelta(seconds=1))
    r = place_order(auth_client, q.data["id"])
    assert r.status_code == 409 and r.data["code"] == "quote_expired"
    assert r.data["details"]["quote"]["id"] != q.data["id"]
    assert Order.objects.count() == 0
    # Con la nueva cotización se puede confirmar
    assert place_order(auth_client, r.data["details"]["quote"]["id"], "key-abcdef-2").status_code == 201


def test_price_change_after_quote_returns_conflict_and_new_quote(auth_client, address):
    offer = factories.make_own_offer(price="10.00", stock=5)
    add_to_cart(auth_client, offer, 1)
    q = get_quote(auth_client, address)
    _reprice(offer, "11.00")
    r = place_order(auth_client, q.data["id"])
    assert r.status_code == 409 and r.data["code"] == "quote_outdated"
    assert r.data["details"]["quote"]["subtotal"] == "11.00"
    assert Inventory.objects.get().reserved == 0


def test_stock_drop_after_quote_is_conflict(auth_client, address):
    offer = factories.make_own_offer(stock=3)
    add_to_cart(auth_client, offer, 3)
    q = get_quote(auth_client, address)
    from apps.inventory.services import set_stock

    set_stock(offer, 1)
    r = place_order(auth_client, q.data["id"])
    assert r.status_code == 409
    assert Order.objects.count() == 0


def test_orders_are_private(auth_client, address):
    add_to_cart(auth_client, factories.make_own_offer(stock=5), 1)
    order_id = place_order(auth_client, get_quote(auth_client, address).data["id"]).data["id"]
    other = client_for(factories.make_user())
    assert other.get("/api/v1/orders/").data["count"] == 0
    assert other.get(f"/api/v1/orders/{order_id}/").status_code == 404
    assert other.post(f"/api/v1/orders/{order_id}/cancel/", {}, format="json").status_code == 404
    assert other.get(f"/api/v1/orders/{order_id}/payments/").status_code == 404
    assert other.post(f"/api/v1/orders/{order_id}/payments/", {}, format="json").status_code == 404
    assert other.get(f"/api/v1/orders/{order_id}/delivery/").status_code == 404
    assert other.post(
        "/api/v1/orders/", {"quote_id": "00000000-0000-0000-0000-000000000000"}, format="json",
        headers={"Idempotency-Key": "key-abcdef-9"},
    ).status_code == 404


def test_customer_cancels_unpaid_order_and_stock_is_released(auth_client, address):
    offer = factories.make_own_offer(stock=5)
    add_to_cart(auth_client, offer, 2)
    order_id = place_order(auth_client, get_quote(auth_client, address).data["id"]).data["id"]
    r = auth_client.post(f"/api/v1/orders/{order_id}/cancel/", {}, format="json")
    assert r.status_code == 200 and r.data["status"] == "CANCELLED"
    assert Inventory.objects.get(offer=offer).reserved == 0
    # Cancelar de nuevo es idempotente
    assert auth_client.post(f"/api/v1/orders/{order_id}/cancel/", {}, format="json").status_code == 200
    assert Inventory.objects.get(offer=offer).reserved == 0
