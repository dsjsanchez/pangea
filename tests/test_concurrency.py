from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import connections
from rest_framework.test import APIClient

from apps.catalog.models import PricingSettings
from apps.delivery.models import DeliveryPricing
from apps.inventory.models import Inventory, StockMovement
from apps.orders.models import Order
from apps.payments.models import PaymentAttempt, PaymentEvent

from . import factories
from .flows import add_to_cart, create_payment, full_order, get_quote, place_order, send_webhook

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def pricing_settings():
    PricingSettings.objects.get_or_create(pk=1)
    DeliveryPricing.objects.get_or_create(pk=1)


def run_parallel(fn, args_list):
    def wrapped(args):
        try:
            return fn(*args)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=len(args_list)) as pool:
        return list(pool.map(wrapped, args_list))


def authed(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def test_two_concurrent_purchases_never_oversell():
    offer = factories.make_own_offer(price="5.00", stock=1)
    buyers = []
    for _ in range(2):
        u = factories.make_user()
        c, a = authed(u), factories.make_address(u)
        add_to_cart(c, offer, 1)
        buyers.append((c, get_quote(c, a).data["id"]))

    results = run_parallel(lambda c, q: place_order(c, q).status_code, buyers)
    assert sorted(results) == [201, 409]
    inv = Inventory.objects.get(offer=offer)
    assert (inv.stock_on_hand, inv.reserved) == (1, 1)
    assert Order.objects.count() == 1


def test_many_buyers_for_limited_stock():
    offer = factories.make_own_offer(price="5.00", stock=3)
    buyers = []
    for _ in range(8):
        u = factories.make_user()
        c, a = authed(u), factories.make_address(u)
        add_to_cart(c, offer, 1)
        buyers.append((c, get_quote(c, a).data["id"]))
    results = run_parallel(lambda c, q: place_order(c, q).status_code, buyers)
    assert results.count(201) == 3 and results.count(409) == 5
    inv = Inventory.objects.get(offer=offer)
    assert inv.reserved == 3 <= inv.stock_on_hand


def test_concurrent_checkout_with_same_idempotency_key_creates_one_order(user, address):
    offer = factories.make_own_offer(price="5.00", stock=10)
    c = authed(user)
    add_to_cart(c, offer, 2)
    quote_id = get_quote(c, address).data["id"]
    results = run_parallel(lambda: place_order(authed(user), quote_id, "same-key-0001"), [()] * 6)
    codes = sorted(r.status_code for r in results)
    assert codes == [200] * 5 + [201]
    assert len({r.data["id"] for r in results}) == 1
    assert Order.objects.count() == 1
    assert Inventory.objects.get(offer=offer).reserved == 2
    assert StockMovement.objects.filter(movement_type="RESERVE").count() == 1


def test_concurrent_duplicate_webhooks_apply_once(user, address):
    offer = factories.make_own_offer(price="5.00", stock=10)
    order, attempt = full_order(authed(user), offer, address, qty=2)
    results = run_parallel(
        lambda: send_webhook(attempt["reference"], amount=attempt["amount"], event_id="evt-dup").data["result"],
        [()] * 6,
    )
    assert results.count("PROCESSED") == 1 and results.count("DUPLICATE") == 5
    inv = Inventory.objects.get(offer=offer)
    assert (inv.stock_on_hand, inv.reserved) == (8, 0)
    assert PaymentEvent.objects.count() == 1
    assert StockMovement.objects.filter(movement_type="CONSUME").count() == 1
    assert Order.objects.get(pk=order["id"]).status == "PREPARING"


def test_concurrent_payment_creation_yields_single_open_attempt(user, address):
    offer = factories.make_own_offer(price="5.00", stock=10)
    c = authed(user)
    add_to_cart(c, offer, 1)
    order = place_order(c, get_quote(c, address).data["id"]).data
    results = run_parallel(lambda: create_payment(authed(user), order["id"]), [()] * 5)
    assert all(r.status_code in (200, 201) for r in results)
    assert PaymentAttempt.objects.count() == 1
    assert len({r.data["reference"] for r in results}) == 1


def test_concurrent_webhook_and_cancel_do_not_corrupt_inventory(user, address):
    offer = factories.make_own_offer(price="5.00", stock=10)
    order, attempt = full_order(authed(user), offer, address, qty=2)

    def pay():
        return send_webhook(attempt["reference"], amount=attempt["amount"]).status_code

    def cancel():
        return authed(user).post(f"/api/v1/orders/{order['id']}/cancel/", {}, format="json").status_code

    run_parallel(lambda f: f(), [(pay,), (cancel,)])
    inv = Inventory.objects.get(offer=offer)
    o = Order.objects.get(pk=order["id"])
    assert inv.reserved == 0 and inv.reserved <= inv.stock_on_hand
    # Estados finales coherentes con el stock: pagado (8) o cancelado/revisión (10)
    if o.status == "PREPARING":
        assert inv.stock_on_hand == 8
    else:
        assert o.status in ("CANCELLED", "PAYMENT_REVIEW") and inv.stock_on_hand == 10
