"""Proveedor SIMULADO para desarrollo y pruebas. No procesa dinero real ni habla con terceros."""

import hashlib
import hmac
import json
from decimal import Decimal, InvalidOperation

from django.conf import settings

from .base import (
    EventStatus,
    InvalidWebhook,
    PaymentProvider,
    ProviderEvent,
    ProviderPayment,
    ProviderStatus,
    ProviderUnavailable,
)

SIGNATURE_HEADER = "X-Fake-Signature"
VALID_STATUSES = {EventStatus.SUCCEEDED, EventStatus.FAILED, EventStatus.PENDING}


def sign(body: bytes, secret: str | None = None) -> str:
    secret = secret if secret is not None else settings.PAYMENT_FAKE_WEBHOOK_SECRET
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def build_event(reference: str, status: str, amount, currency="USD", event_id: str | None = None):
    """Devuelve (cuerpo, cabeceras) firmados; usado por pruebas y por `simulate_payment`."""
    import uuid

    body = json.dumps(
        {
            "event_id": event_id or uuid.uuid4().hex,
            "reference": reference,
            "status": status,
            "amount": str(amount),
            "currency": currency,
        }
    ).encode()
    return body, {SIGNATURE_HEADER: sign(body)}


class FakePaymentProvider(PaymentProvider):
    name = "fake"
    supports_refund = True

    def __init__(self):
        if not settings.PAYMENT_FAKE_ENABLED or not settings.PAYMENT_FAKE_WEBHOOK_SECRET:
            raise ProviderUnavailable("El proveedor simulado está deshabilitado.")

    def create_payment(self, attempt) -> ProviderPayment:
        return ProviderPayment(
            external_id=f"fake-{attempt.reference}",
            checkout_url=f"{settings.PAYMENT_FAKE_CHECKOUT_URL.rstrip('/')}/{attempt.reference}",
            raw={"external_id": f"fake-{attempt.reference}"},
        )

    def verify_event(self, headers, body: bytes) -> ProviderEvent:
        provided = headers.get(SIGNATURE_HEADER, "")
        if not provided or not hmac.compare_digest(provided, sign(body)):
            raise InvalidWebhook("firma inválida")
        try:
            data = json.loads(body)
            status = data["status"]
            if status not in VALID_STATUSES:
                raise ValueError("estado desconocido")
            return ProviderEvent(
                event_id=str(data["event_id"])[:128],
                reference=str(data["reference"])[:64],
                status=status,
                amount=Decimal(str(data["amount"])),
                currency=str(data.get("currency", "USD")),
                raw=data,
            )
        except (ValueError, KeyError, TypeError, InvalidOperation) as exc:
            raise InvalidWebhook("cuerpo inválido") from exc

    def get_status(self, attempt) -> ProviderStatus:
        simulated = attempt.provider_payload.get("simulated_status", EventStatus.PENDING)
        return ProviderStatus(simulated, attempt.amount, attempt.currency, attempt.reference)

    def refund(self, attempt, amount: Decimal) -> dict:
        return {"refund_id": f"fake-refund-{attempt.reference}", "amount": str(amount)}
