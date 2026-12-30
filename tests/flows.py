from rest_framework.test import APIClient

from apps.payments.providers.fake import build_event


def add_to_cart(c, offer, qty=1, product_unit=None):
    product_unit_id = (product_unit or offer.default_unit).pk
    return c.post(
        "/api/v1/cart/items/",
        {
            "market_id": offer.default_market_id,
            "offer_id": offer.pk,
            "product_unit_id": product_unit_id,
            "quantity": qty,
        },
        format="json",
    )


def get_quote(c, address):
    return c.post("/api/v1/checkout/quote/", {"address_id": address.pk}, format="json")


def place_order(c, quote_id, key="idem-key-00001"):
    return c.post("/api/v1/orders/", {"quote_id": str(quote_id)}, format="json", headers={"Idempotency-Key": key})


def create_payment(c, order_id, key=None, provider="fake"):
    headers = {"Idempotency-Key": key} if key else {}
    return c.post(f"/api/v1/orders/{order_id}/payments/", {"provider": provider}, format="json", headers=headers)


def send_webhook(reference, status="SUCCEEDED", amount=None, event_id=None, currency="USD", provider="fake"):
    body, headers = build_event(reference, status, amount, currency, event_id)
    return APIClient().post(
        f"/api/v1/webhooks/payments/{provider}/", data=body, content_type="application/json",
        headers=headers,
    )


def full_order(c, offer, address, qty=1, key="idem-key-00001", provider="fake"):
    """Carrito -> cotización -> pedido -> intento de pago. Devuelve (order_json, attempt_json)."""
    assert add_to_cart(c, offer, qty).status_code == 201
    q = get_quote(c, address)
    assert q.status_code == 201, q.data
    o = place_order(c, q.data["id"], key)
    assert o.status_code == 201, o.data
    p = create_payment(c, o.data["id"], provider=provider)
    assert p.status_code == 201, p.data
    return o.data, p.data
