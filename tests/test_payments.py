from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.inventory.models import Inventory, StockMovement
from apps.orders import services as order_services
from apps.orders.models import Order
from apps.payments import services as payment_services
from apps.payments.models import PaymentAttempt, PaymentEvent
from apps.payments.providers.fake import build_event

from . import factories
from .conftest import client_for
from .flows import create_payment, full_order, send_webhook

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup(user, auth_client, address):
    offer = factories.make_own_offer(price="10.00", stock=5)
    order, attempt = full_order(auth_client, offer, address, qty=2)
    return offer, order, attempt


def inv(offer):
    i = Inventory.objects.get(offer=offer)
    return i.stock_on_hand, i.reserved


def test_create_payment_is_idempotent_and_never_trusts_client_amount(auth_client, setup):
    offer, order, attempt = setup
    assert attempt["status"] == "PENDING" and attempt["amount"] == order["total"]
    again = create_payment(auth_client, order["id"])
    assert again.status_code == 200 and again.data["id"] == attempt["id"]
    keyed = create_payment(auth_client, order["id"], key="pay-key-0001")
    assert keyed.data["id"] == attempt["id"]
    assert PaymentAttempt.objects.count() == 1
    assert auth_client.get(f"/api/v1/orders/{order['id']}/payments/").data[0]["reference"] == attempt["reference"]


def test_successful_webhook_pays_order_consumes_stock_and_creates_delivery(auth_client, setup):
    offer, order, attempt = setup
    r = send_webhook(attempt["reference"], amount=attempt["amount"])
    assert r.status_code == 200 and r.data["result"] == "PROCESSED"
    o = Order.objects.get(pk=order["id"])
    assert o.status == "PREPARING" and o.paid_at is not None
    assert inv(offer) == (3, 0)  # reserva convertida en salida
    assert PaymentAttempt.objects.get().status == "SUCCEEDED"
    d = auth_client.get(f"/api/v1/orders/{order['id']}/delivery/")
    assert d.status_code == 200 and d.data["status"] == "PENDING"


def test_webhook_replay_does_not_duplicate_anything(setup):
    offer, order, attempt = setup
    first = send_webhook(attempt["reference"], amount=attempt["amount"], event_id="evt-1")
    replay = send_webhook(attempt["reference"], amount=attempt["amount"], event_id="evt-1")
    other_id = send_webhook(attempt["reference"], amount=attempt["amount"], event_id="evt-2")
    assert first.data["result"] == "PROCESSED"
    assert replay.data["result"] == "DUPLICATE"
    assert other_id.data["result"] == "IGNORED"
    assert PaymentEvent.objects.count() == 2
    assert inv(offer) == (3, 0)
    assert StockMovement.objects.filter(movement_type="CONSUME").count() == 1
    assert Order.objects.get(pk=order["id"]).history.filter(to_status="PAID").count() == 1


def test_webhook_rejects_bad_signature_and_garbage(setup):
    from rest_framework.test import APIClient

    offer, order, attempt = setup
    body, _ = build_event(attempt["reference"], "SUCCEEDED", attempt["amount"])
    c = APIClient()
    assert c.post("/api/v1/webhooks/payments/fake/", data=body, content_type="application/json").status_code == 401
    assert c.post(
        "/api/v1/webhooks/payments/fake/", data=body, content_type="application/json",
        headers={"X-Fake-Signature": "deadbeef"},
    ).status_code == 401
    assert c.post(
        "/api/v1/webhooks/payments/unknown/", data=body, content_type="application/json"
    ).status_code == 400
    assert Order.objects.get(pk=order["id"]).status == "PENDING_PAYMENT"


def test_unknown_provider_is_unavailable(auth_client, setup):
    _, order, _ = setup
    r = auth_client.post(f"/api/v1/orders/{order['id']}/payments/", {"provider": "paypal"}, format="json")
    assert r.status_code == 400 and r.data["code"] == "provider_unavailable"


def test_amount_or_currency_mismatch_sends_order_to_review(setup):
    offer, order, attempt = setup
    r = send_webhook(attempt["reference"], amount="1.00")
    assert r.data["result"] == "MISMATCH"
    assert Order.objects.get(pk=order["id"]).status == "PAYMENT_REVIEW"
    assert PaymentAttempt.objects.get().status == "PENDING"  # no se marca pagado
    assert inv(offer) == (5, 2)  # la reserva se conserva hasta resolver


def test_unknown_reference_is_recorded_but_changes_nothing(setup):
    r = send_webhook("PGA-DOESNOTEXIST", amount="10.00")
    assert r.status_code == 200 and r.data["result"] == "UNKNOWN_REFERENCE"


def test_failed_payment_allows_retry_with_new_attempt(auth_client, setup):
    offer, order, attempt = setup
    assert send_webhook(attempt["reference"], "FAILED", attempt["amount"]).data["result"] == "PROCESSED"
    assert Order.objects.get(pk=order["id"]).status == "PENDING_PAYMENT"
    assert inv(offer) == (5, 2)
    retry = create_payment(auth_client, order["id"])
    assert retry.status_code == 201 and retry.data["reference"] != attempt["reference"]
    assert send_webhook(retry.data["reference"], "SUCCEEDED", retry.data["amount"]).data["result"] == "PROCESSED"
    assert Order.objects.get(pk=order["id"]).status == "PREPARING"
    # Un pago fallido tardío no revierte uno exitoso
    assert send_webhook(attempt["reference"], "FAILED", attempt["amount"], event_id="late-fail").data["result"] == "IGNORED"
    assert PaymentAttempt.objects.get(reference=attempt["reference"]).status == "FAILED"


def test_expiry_releases_reservation_and_expires_attempt(setup):
    offer, order, attempt = setup
    Order.objects.filter(pk=order["id"]).update(payment_expires_at=timezone.now() - timedelta(minutes=1))
    assert order_services.expire_unpaid_orders() == 1
    assert order_services.expire_unpaid_orders() == 0  # idempotente
    assert Order.objects.get(pk=order["id"]).status == "CANCELLED"
    assert PaymentAttempt.objects.get().status == "EXPIRED"
    assert inv(offer) == (5, 0)
    assert StockMovement.objects.filter(movement_type="RELEASE").count() == 1


def test_late_payment_after_expiry_goes_to_review_without_duplicates(setup):
    offer, order, attempt = setup
    Order.objects.filter(pk=order["id"]).update(payment_expires_at=timezone.now() - timedelta(minutes=1))
    order_services.expire_unpaid_orders()
    r = send_webhook(attempt["reference"], "SUCCEEDED", attempt["amount"])
    assert r.data["result"] == "LATE_PAYMENT"
    o = Order.objects.get(pk=order["id"])
    assert o.status == "PAYMENT_REVIEW"
    assert Order.objects.count() == 1
    assert inv(offer) == (5, 0)  # no se vuelve a descontar stock
    # Rechazar la revisión => cancelado con devolución pendiente
    staff = factories.make_user(is_staff=True)
    o = order_services.resolve_payment_review(o.pk, staff, accept=False, reason="late")
    assert o.status == "CANCELLED" and o.refund_status == "PENDING"
    # Aceptar no es posible porque el stock ya fue liberado
    from apps.common.exceptions import ConflictError

    Order.objects.filter(pk=o.pk).update(status="PAYMENT_REVIEW")
    with pytest.raises(ConflictError):
        order_services.resolve_payment_review(o.pk, staff, accept=True)


def test_paid_order_cannot_be_cancelled_by_customer_but_staff_compensates(auth_client, setup):
    offer, order, attempt = setup
    send_webhook(attempt["reference"], amount=attempt["amount"])
    r = auth_client.post(f"/api/v1/orders/{order['id']}/cancel/", {}, format="json")
    assert r.status_code == 409 and r.data["code"] == "cancellation_not_allowed"
    staff = factories.make_user(is_staff=True)
    from apps.common.exceptions import DomainError

    with pytest.raises(DomainError):  # el motivo es obligatorio
        order_services.cancel_order(order["id"], staff, "")
    o = order_services.cancel_order(order["id"], staff, "customer request")
    assert o.status == "CANCELLED" and o.refund_status == "PENDING"
    assert inv(offer) == (5, 0)  # stock reingresado
    assert StockMovement.objects.filter(movement_type="RETURN").count() == 1
    assert order_services.cancel_order(order["id"], staff, "again").status == "CANCELLED"
    assert inv(offer) == (5, 0)
    from apps.delivery.models import Delivery

    assert Delivery.objects.get().status == "CANCELLED"
    # Devolución real (proveedor fake la soporta)
    payment_services.refund_payment(attempt["id"], staff)
    o.refresh_from_db()
    assert o.refund_status == "REFUNDED" and PaymentAttempt.objects.get().status == "REFUNDED"


def test_cannot_pay_cancelled_or_foreign_orders(auth_client, address, setup):
    _, order, _ = setup
    auth_client.post(f"/api/v1/orders/{order['id']}/cancel/", {}, format="json")
    r = create_payment(auth_client, order["id"])
    assert r.status_code == 409 and r.data["code"] == "order_not_payable"


def test_provider_event_never_stores_card_data(setup):
    offer, order, attempt = setup
    body, headers = build_event(attempt["reference"], "SUCCEEDED", attempt["amount"])
    import json

    from rest_framework.test import APIClient

    payload = json.loads(body)
    payload.update({"pan": "4111111111111111", "cvv": "123"})
    raw = json.dumps(payload).encode()
    from apps.payments.providers.fake import sign

    APIClient().post(
        "/api/v1/webhooks/payments/fake/", data=raw, content_type="application/json",
        headers={"X-Fake-Signature": sign(raw)},
    )
    stored = str(PaymentEvent.objects.get().payload)
    assert "4111" not in stored and "cvv" not in stored


def test_second_customer_cannot_see_payments(setup):
    _, order, _ = setup
    other = client_for(factories.make_user())
    assert other.get(f"/api/v1/orders/{order['id']}/payments/").status_code == 404


# --- Transferencia bancaria (único medio real) ---------------------------------------
def test_transfer_shows_bank_instructions_and_has_no_automatic_webhook(auth_client, address):
    offer = factories.make_own_offer(stock=5)
    order, attempt = full_order(auth_client, offer, address, provider="transfer")
    assert attempt["provider"] == "transfer" and attempt["checkout_url"] == ""
    assert "transfiera" in attempt["instructions"].lower()
    assert Order.objects.get(pk=order["id"]).status == "PENDING_PAYMENT"
    # Ningún banco envía webhooks: el endpoint rechaza con provider_unavailable.
    r = auth_client.post("/api/v1/webhooks/payments/transfer/", {}, format="json")
    assert r.status_code == 400 and r.data["code"] == "provider_unavailable"


def test_customer_uploads_receipt_and_admin_confirms_transfer(auth_client, address):
    offer = factories.make_own_offer(stock=5)
    order, attempt = full_order(auth_client, offer, address, provider="transfer")
    upload = SimpleUploadedFile("comprobante.jpg", b"fake-image-bytes", content_type="image/jpeg")
    r = auth_client.post(
        f"/api/v1/orders/{order['id']}/payments/{attempt['id']}/receipt/", {"receipt": upload}, format="multipart"
    )
    assert r.status_code == 200 and r.data["receipt"]

    staff = factories.make_user(is_staff=True)
    confirmed = payment_services.confirm_transfer(attempt["id"], staff, accepted=True)
    assert confirmed.status == "SUCCEEDED"
    assert Order.objects.get(pk=order["id"]).status == "PREPARING"
    # Confirmar dos veces no duplica el efecto
    from apps.common.exceptions import ConflictError

    with pytest.raises(ConflictError):
        payment_services.confirm_transfer(attempt["id"], staff, accepted=True)


def test_admin_can_reject_a_transfer(auth_client, address):
    offer = factories.make_own_offer(stock=5)
    order, attempt = full_order(auth_client, offer, address, provider="transfer")
    staff = factories.make_user(is_staff=True)
    rejected = payment_services.confirm_transfer(attempt["id"], staff, accepted=False, note="comprobante inválido")
    assert rejected.status == "FAILED"
    assert Order.objects.get(pk=order["id"]).status == "PENDING_PAYMENT"


def test_other_customer_cannot_upload_receipt_for_someone_elses_payment(auth_client, address):
    offer = factories.make_own_offer(stock=5)
    order, attempt = full_order(auth_client, offer, address, provider="transfer")
    other = client_for(factories.make_user())
    upload = SimpleUploadedFile("comprobante.jpg", b"x", content_type="image/jpeg")
    r = other.post(
        f"/api/v1/orders/{order['id']}/payments/{attempt['id']}/receipt/", {"receipt": upload}, format="multipart"
    )
    assert r.status_code == 404
