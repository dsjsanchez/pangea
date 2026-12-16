import logging
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.common.alerts import send_alert
from apps.common.audit import record_audit
from apps.common.context import bind_order
from apps.common.exceptions import ConflictError, DomainError, NotFoundError, ProviderError
from apps.orders import services as order_services
from apps.orders.models import Order

from .models import PaymentAttempt, PaymentEvent
from .providers.base import EventStatus, InvalidWebhook, ProviderEvent, ProviderUnavailable, sanitize_payload
from .providers.registry import get_provider

logger = logging.getLogger(__name__)
A = PaymentAttempt.Status


class WebhookRejected(DomainError):
    status_code = 401
    default_code = "invalid_webhook"


def _provider(name):
    try:
        return get_provider(name)
    except ProviderUnavailable as exc:
        raise DomainError(str(exc), code="provider_unavailable")


# --- Creación de intentos -----------------------------------------------------
def create_payment(order_id, user, provider_name: str, idempotency_key: str = "") -> tuple[PaymentAttempt, bool]:
    provider = _provider(provider_name)
    created = False
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(pk=order_id, user=user).first()
        if order is None:
            raise NotFoundError()
        bind_order(order.pk)
        if idempotency_key:
            existing = PaymentAttempt.objects.filter(order=order, idempotency_key=idempotency_key).first()
            if existing:
                if existing.provider != provider_name:
                    raise ConflictError("La Idempotency-Key ya se usó con otro proveedor.", code="idempotency_conflict")
                return existing, False
        if order.status != Order.Status.PENDING_PAYMENT or order.payment_expires_at <= timezone.now():
            raise ConflictError("El pedido no admite pagos.", code="order_not_payable")
        attempt = order.payment_attempts.filter(status__in=PaymentAttempt.OPEN_STATUSES).first()
        if attempt:
            if attempt.provider != provider_name:
                raise ConflictError("Ya hay un pago en curso con otro proveedor.", code="payment_in_progress")
        else:
            attempt = PaymentAttempt.objects.create(
                order=order,
                provider=provider_name,
                reference=f"PGA-{uuid.uuid4().hex[:24].upper()}",
                idempotency_key=idempotency_key,
                amount=order.total,
                currency=order.currency,
                expires_at=order.payment_expires_at,
            )
            created = True
            record_audit(user, "payment.attempt_created", attempt, {"provider": provider_name})

    if attempt.status == A.CREATED:
        try:
            result = provider.create_payment(attempt)  # fuera de la transacción: llamada externa
        except Exception as exc:
            logger.exception("provider create_payment failed", extra={"order_id": str(order_id)})
            raise ProviderError("No se pudo iniciar el pago con el proveedor.", code="provider_error") from exc
        with transaction.atomic():
            attempt = PaymentAttempt.objects.select_for_update().get(pk=attempt.pk)
            if attempt.status == A.CREATED:
                attempt.status = A.PENDING
                attempt.checkout_url = result.checkout_url
                attempt.instructions = result.instructions
                attempt.provider_payload = {**attempt.provider_payload, **sanitize_payload(result.raw)}
                attempt.save(update_fields=["status", "checkout_url", "instructions", "provider_payload", "updated_at"])
    return attempt, created


def upload_receipt(order_id, attempt_id, user, uploaded_file) -> PaymentAttempt:
    """El cliente adjunta el comprobante de transferencia a su propio intento de pago, mientras siga pendiente."""
    attempt = PaymentAttempt.objects.filter(pk=attempt_id, order_id=order_id, order__user=user).first()
    if attempt is None:
        raise NotFoundError()
    if attempt.status not in PaymentAttempt.OPEN_STATUSES:
        raise ConflictError("Este intento de pago ya no admite comprobante.", code="invalid_state")
    if uploaded_file.size > settings.PAYMENT_RECEIPT_MAX_BYTES:
        raise DomainError("El comprobante supera el tamaño máximo permitido.", code="file_too_large")
    attempt.receipt = uploaded_file
    attempt.save(update_fields=["receipt", "updated_at"])
    record_audit(user, "payment.receipt_uploaded", attempt)
    return attempt


# --- Eventos / webhooks ---------------------------------------------------------
def handle_webhook(provider_name: str, headers, body: bytes) -> str:
    provider = _provider(provider_name)
    try:
        event = provider.verify_event(headers, body)
    except InvalidWebhook:
        send_alert("invalid webhook signature", provider=provider_name)
        raise WebhookRejected("Webhook no auténtico.")
    except ProviderUnavailable as exc:
        raise DomainError(str(exc), code="provider_unavailable")
    return process_event(provider_name, event)


def process_event(provider_name: str, event: ProviderEvent) -> str:
    """Idempotente por (proveedor, event_id). Devuelve el resultado del procesamiento."""
    payload = sanitize_payload(event.raw)
    attempt = PaymentAttempt.objects.filter(provider=provider_name, reference=event.reference).first()
    if attempt is None:
        pe, created = PaymentEvent.objects.get_or_create(
            provider=provider_name,
            provider_event_id=event.event_id,
            defaults={"payload": payload, "result": "UNKNOWN_REFERENCE", "processed_at": timezone.now()},
        )
        if created:
            send_alert("payment event with unknown reference", provider=provider_name, event_id=event.event_id)
        return pe.result

    with transaction.atomic():
        # Orden de bloqueo: pedido -> intento (igual que el resto del sistema).
        order = Order.objects.select_for_update().get(pk=attempt.order_id)
        attempt = PaymentAttempt.objects.select_for_update().get(pk=attempt.pk)
        bind_order(order.pk)
        pe, created = PaymentEvent.objects.get_or_create(
            provider=provider_name,
            provider_event_id=event.event_id,
            defaults={"attempt": attempt, "payload": payload},
        )
        if not created:
            return "DUPLICATE"
        result = _apply(order, attempt, event)
        pe.result = result
        pe.processed_at = timezone.now()
        pe.save(update_fields=["result", "processed_at"])
    logger.info(
        "payment event processed",
        extra={"order_id": str(order.pk), "provider": provider_name, "result": result, "status": event.status},
    )
    return result


def _apply(order: Order, attempt: PaymentAttempt, event: ProviderEvent) -> str:
    if event.status == EventStatus.SUCCEEDED:
        if event.amount != attempt.amount or event.currency != attempt.currency:
            record_audit(None, "payment.mismatch", attempt, {"event_id": event.event_id})
            send_alert("payment amount/currency mismatch", order_id=str(order.pk), reference=attempt.reference)
            if order.status == Order.Status.PENDING_PAYMENT:
                order_services.transition_order(order.pk, Order.Status.PAYMENT_REVIEW, None, "payment mismatch")
            return "MISMATCH"
        if attempt.status in (A.SUCCEEDED, A.REFUNDED):
            return "IGNORED"
        attempt.status = A.SUCCEEDED
        attempt.save(update_fields=["status", "updated_at"])
        record_audit(None, "payment.succeeded", attempt)
        if order.status == Order.Status.PENDING_PAYMENT:
            order_services.mark_order_paid(order.pk)
            return "PROCESSED"
        if order.status == Order.Status.CANCELLED:
            order_services.transition_order(order.pk, Order.Status.PAYMENT_REVIEW, None, "late payment")
            send_alert("late payment on cancelled order", order_id=str(order.pk), reference=attempt.reference)
            return "LATE_PAYMENT"
        if order.status == Order.Status.PAYMENT_REVIEW:
            return "PROCESSED"
        send_alert("duplicate payment on paid order", order_id=str(order.pk), reference=attempt.reference)
        record_audit(None, "payment.duplicate", attempt)
        return "DUPLICATE_PAYMENT"

    if event.status == EventStatus.FAILED:
        if attempt.status in PaymentAttempt.OPEN_STATUSES:
            attempt.status = A.FAILED
            attempt.save(update_fields=["status", "updated_at"])
            return "PROCESSED"
        return "IGNORED"

    if attempt.status == A.CREATED:  # PENDING
        attempt.status = A.PENDING
        attempt.save(update_fields=["status", "updated_at"])
        return "PROCESSED"
    return "IGNORED"


# --- Confirmación manual de transferencias -----------------------------------------
def confirm_transfer(attempt_id, actor, accepted: bool, note: str = "") -> PaymentAttempt:
    """Un administrador confirma (o rechaza) una transferencia tras verificar el comprobante.
    Reutiliza el mismo camino que un webhook: no duplica pagos ni pedidos."""
    attempt = PaymentAttempt.objects.get(pk=attempt_id)
    if attempt.provider != "transfer":
        raise DomainError("Solo las transferencias se confirman manualmente.", code="invalid_provider")
    if attempt.status not in PaymentAttempt.OPEN_STATUSES:
        raise ConflictError("Este intento de pago ya fue resuelto.", code="invalid_state")
    event = ProviderEvent(
        event_id=f"manual:{attempt.pk}:{timezone.now().timestamp()}",
        reference=attempt.reference,
        status=EventStatus.SUCCEEDED if accepted else EventStatus.FAILED,
        amount=attempt.amount,
        currency=attempt.currency,
        raw={"note": note[:200], "confirmed_by": actor.pk if actor else None},
    )
    process_event("transfer", event)
    record_audit(actor, "payment.transfer_confirmed" if accepted else "payment.transfer_rejected", attempt, {"note": note[:200]})
    return PaymentAttempt.objects.get(pk=attempt_id)


# --- Reconciliación -----------------------------------------------------------------
def reconcile_attempt(attempt_id) -> str | None:
    attempt = PaymentAttempt.objects.get(pk=attempt_id)
    if attempt.status not in PaymentAttempt.OPEN_STATUSES:
        return None
    try:
        provider = get_provider(attempt.provider)
        status = provider.get_status(attempt)
    except ProviderUnavailable:
        return None
    except Exception:
        logger.exception("reconcile failed", extra={"order_id": str(attempt.order_id)})
        return None
    if status.status == EventStatus.PENDING:
        return None
    event = ProviderEvent(
        event_id=f"reconcile:{attempt.reference}:{status.status}",
        reference=attempt.reference,
        status=status.status,
        amount=status.amount,
        currency=status.currency,
        raw={"reference": attempt.reference, "status": status.status},
    )
    return process_event(attempt.provider, event)


def reconcile_order_payments(order_id) -> None:
    for attempt_id in PaymentAttempt.objects.filter(
        order_id=order_id, status__in=PaymentAttempt.OPEN_STATUSES
    ).values_list("pk", flat=True):
        reconcile_attempt(attempt_id)


def reconcile_pending_payments(batch: int = 200) -> int:
    cutoff = timezone.now() - timedelta(minutes=settings.PAYMENT_RECONCILE_AFTER_MINUTES)
    ids = list(
        PaymentAttempt.objects.filter(status=A.PENDING, updated_at__lte=cutoff)
        .order_by("updated_at")
        .values_list("pk", flat=True)[:batch]
    )
    handled = 0
    for attempt_id in ids:
        if reconcile_attempt(attempt_id):
            handled += 1
    return handled


def refund_payment(attempt_id, actor) -> PaymentAttempt:
    with transaction.atomic():
        order_id = PaymentAttempt.objects.values_list("order_id", flat=True).get(pk=attempt_id)
        order = Order.objects.select_for_update().get(pk=order_id)
        attempt = PaymentAttempt.objects.select_for_update().get(pk=attempt_id)
        if attempt.status != A.SUCCEEDED:
            raise ConflictError("Solo se devuelven pagos exitosos.", code="invalid_state")
        provider = _provider(attempt.provider)
        if not provider.supports_refund:
            raise DomainError("El proveedor no soporta devoluciones.", code="refund_not_supported")
        provider.refund(attempt, attempt.amount)
        attempt.status = A.REFUNDED
        attempt.save(update_fields=["status", "updated_at"])
        if order.refund_status == Order.RefundStatus.PENDING:
            order.refund_status = Order.RefundStatus.REFUNDED
            order.save(update_fields=["refund_status", "updated_at"])
        record_audit(actor, "payment.refunded", attempt)
    return attempt
