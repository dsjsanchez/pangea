import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Address
from apps.carts.models import Cart
from apps.carts.services import get_active_cart, load_lines
from apps.catalog.models import Market
from apps.common.audit import record_audit
from apps.common.context import bind_order
from apps.common.exceptions import ConflictError, DomainError, NotFoundError
from apps.common.tasks_utils import enqueue_on_commit
from apps.delivery import services as delivery_services
from apps.inventory import services as inventory_services

from .models import Order, OrderItem, OrderStatusHistory, Quote

logger = logging.getLogger(__name__)
CENT = Decimal("0.01")
O = Order.Status  # noqa: E741
_ROUTE_NOT_PREPARED = object()


def money(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


# --- Cotización -------------------------------------------------------------
@dataclass
class PricedLine:
    offer_id: int
    product_unit_id: int
    product_id: int
    product_name: str
    product_sku: str
    product_brand: str
    provider_name: str
    unit: str
    unit_factor: int
    quantity: int
    unit_price: Decimal
    tax_rate: Decimal
    tax_amount: Decimal
    line_total: Decimal


@dataclass
class Pricing:
    lines: list[PricedLine]
    subtotal: Decimal
    tax_total: Decimal
    delivery_fee: Decimal
    delivery_truck_surcharge: Decimal
    delivery_requires_truck: bool
    delivery_zone: str
    total: Decimal
    fingerprint: str


def price_cart(cart: Cart, address: Address, route=_ROUTE_NOT_PREPARED) -> Pricing:
    cart_lines = load_lines(cart)
    if not cart_lines:
        raise DomainError("El carrito está vacío.", code="cart_empty")
    problems = [
        {"offer_id": line.offer.pk, "issues": line.issues} for line in cart_lines if line.issues
    ]
    if problems:
        raise ConflictError(
            "Hay productos no disponibles o sin stock suficiente.",
            code="cart_has_unavailable_items",
            details={"items": problems},
        )
    priced = []
    for line in cart_lines:
        offer, product = line.offer, line.offer.product
        product_unit = line.item.product_unit
        rate = product.tax_rate if product.tax_rate is not None else settings.DEFAULT_TAX_RATE
        line_total = money(line.unit_price * line.item.quantity)
        priced.append(
            PricedLine(
                offer_id=offer.pk,
                product_unit_id=product_unit.pk,
                product_id=product.pk,
                product_name=product.name,
                product_sku=product.internal_sku,
                product_brand=product.brand,
                provider_name=offer.store.name,
                unit=product_unit.sale_unit.name,
                unit_factor=product_unit.sale_unit.factor,
                quantity=line.item.quantity,
                unit_price=line.unit_price,
                tax_rate=Decimal(rate),
                tax_amount=money(line_total * Decimal(rate)),
                line_total=line_total,
            )
        )
    subtotal = sum((p.line_total for p in priced), Decimal("0.00"))
    tax_total = sum((p.tax_amount for p in priced), Decimal("0.00"))
    if route is _ROUTE_NOT_PREPARED:
        route = delivery_services.prepare_route(cart.market, address)
    fee, zone, truck_surcharge, requires_truck = delivery_services.compute_delivery_fee(
        address, cart.market, subtotal, route,
    )
    total = subtotal + tax_total + money(fee)
    fingerprint = hashlib.sha256(
        json.dumps(
            {
                "address": address.pk,
                "market": cart.market_id,
                "delivery_location": [
                    str(address.latitude), str(address.longitude),
                    str(cart.market.latitude), str(cart.market.longitude),
                    address.address_line, address.city, address.reference,
                ],
                "lines": [
                    [p.offer_id, p.product_unit_id, p.quantity, str(p.unit_price), str(p.tax_rate), line.offer.available_stock]
                    for p, line in zip(priced, cart_lines, strict=True)
                ],
                "fee": str(money(fee)),
                "truck_surcharge": str(money(truck_surcharge)),
                "requires_truck": requires_truck,
                "total": str(total),
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()
    return Pricing(
        lines=priced,
        subtotal=subtotal,
        tax_total=tax_total,
        delivery_fee=money(fee),
        delivery_truck_surcharge=money(truck_surcharge),
        delivery_requires_truck=requires_truck,
        delivery_zone=zone,
        total=total,
        fingerprint=fingerprint,
    )


def _line_json(p: PricedLine) -> dict:
    return {
        "offer_id": p.offer_id,
        "product_unit_id": p.product_unit_id,
        "product_id": p.product_id,
        "product_name": p.product_name,
        "provider_name": p.provider_name,
        "unit": p.unit,
        "quantity": p.quantity,
        "unit_price": str(p.unit_price),
        "tax_rate": str(p.tax_rate),
        "tax_amount": str(p.tax_amount),
        "line_total": str(p.line_total),
    }


def create_quote(user, address_id: int) -> Quote:
    address = Address.objects.filter(pk=address_id, user=user).first()
    if address is None:
        raise NotFoundError("Dirección no encontrada.")
    cart = get_active_cart(user)
    pricing = price_cart(cart, address)
    return Quote.objects.create(
        user=user,
        market=cart.market,
        address=address,
        fingerprint=pricing.fingerprint,
        lines=[_line_json(p) for p in pricing.lines],
        currency=settings.CURRENCY,
        subtotal=pricing.subtotal,
        tax_total=pricing.tax_total,
        delivery_fee=pricing.delivery_fee,
        delivery_truck_surcharge=pricing.delivery_truck_surcharge,
        delivery_requires_truck=pricing.delivery_requires_truck,
        total=pricing.total,
        delivery_zone=pricing.delivery_zone,
        expires_at=timezone.now() + timedelta(seconds=settings.QUOTE_TTL_SECONDS),
    )


# --- Pedido -----------------------------------------------------------------
class QuoteConflict(ConflictError):
    def __init__(self, message, code, quote=None):
        super().__init__(message, code)
        self.quote = quote


class _StaleQuote(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message


def _request_hash(quote_id) -> str:
    return hashlib.sha256(f"quote:{quote_id}".encode()).hexdigest()


def create_order(user, idempotency_key: str, quote_id) -> tuple[Order, bool]:
    """Devuelve (pedido, creado). Misma clave + mismo cuerpo -> pedido existente; cuerpo distinto -> 409."""
    request_hash = _request_hash(quote_id)
    address_id = None
    route = None
    quote_hint = Quote.objects.select_related("address", "market").filter(pk=quote_id, user=user).first()
    if (
        quote_hint is not None
        and quote_hint.market_id is not None
        and quote_hint.consumed_at is None
        and quote_hint.expires_at > timezone.now()
        and not Order.objects.filter(user=user, idempotency_key=idempotency_key).exists()
    ):
        route = delivery_services.prepare_route(quote_hint.market, quote_hint.address)
    try:
        with transaction.atomic():
            # Serializa los checkouts del mismo usuario (idempotencia sin carreras).
            get_user_model().objects.select_for_update().get(pk=user.pk)
            existing = Order.objects.filter(user=user, idempotency_key=idempotency_key).first()
            if existing:
                if existing.request_hash != request_hash:
                    raise ConflictError(
                        "La Idempotency-Key ya se usó con una solicitud distinta.", code="idempotency_conflict"
                    )
                return existing, False

            quote = Quote.objects.select_related("address").filter(pk=quote_id, user=user).first()
            if quote is None:
                raise NotFoundError("Cotización no encontrada.")
            address_id = quote.address_id
            if quote.consumed_at is not None:
                raise ConflictError("La cotización ya fue utilizada.", code="quote_already_used")
            if quote.expires_at <= timezone.now():
                raise _StaleQuote("quote_expired", "La cotización venció.")
            cart = Cart.objects.select_for_update().filter(user=user, is_active=True).first()
            if cart is None:
                raise DomainError("El carrito está vacío.", code="cart_empty")
            if cart.market_id != quote.market_id:
                raise _StaleQuote("quote_outdated", "El mercado del carrito cambió; confirme una nueva cotización.")
            quote.address = Address.objects.select_for_update().get(pk=quote.address_id)
            pricing = price_cart(cart, quote.address, route)
            if pricing.fingerprint != quote.fingerprint:
                raise _StaleQuote("quote_outdated", "Precios, stock o tarifa cambiaron; confirme la nueva cotización.")
            market = Market.objects.select_for_update().get(pk=cart.market_id)
            if (market.latitude, market.longitude) != (cart.market.latitude, cart.market.longitude):
                raise _StaleQuote("quote_outdated", "La ubicación del mercado cambió; confirme una nueva cotización.")
            order = _persist_order(user, quote, pricing, cart, idempotency_key, request_hash)
    except _StaleQuote as stale:
        try:
            fresh = create_quote(user, address_id)
        except DomainError:
            fresh = None
        raise QuoteConflict(stale.message, stale.code, fresh)
    return order, True


def _persist_order(user, quote, pricing, cart, idempotency_key, request_hash) -> Order:
    now = timezone.now()
    address = quote.address
    order = Order.objects.create(
        user=user,
        market=cart.market,
        market_name=cart.market.name,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        quote=quote,
        currency=settings.CURRENCY,
        subtotal=pricing.subtotal,
        tax_total=pricing.tax_total,
        delivery_fee=pricing.delivery_fee,
        delivery_truck_surcharge=pricing.delivery_truck_surcharge,
        delivery_requires_truck=pricing.delivery_requires_truck,
        total=pricing.total,
        shipping_address_line=address.address_line,
        shipping_city=address.city,
        shipping_reference=address.reference,
        shipping_latitude=address.latitude,
        shipping_longitude=address.longitude,
        delivery_zone=pricing.delivery_zone,
        payment_expires_at=now + timedelta(minutes=settings.PAYMENT_WINDOW_MINUTES),
    )
    OrderItem.objects.bulk_create(
        OrderItem(
            order=order,
            offer_id=p.offer_id,
            product_name=p.product_name,
            product_sku=p.product_sku,
            product_brand=p.product_brand,
            provider_name=p.provider_name,
            unit=p.unit,
            unit_factor=p.unit_factor,
            quantity=p.quantity,
            unit_price=p.unit_price,
            tax_rate=p.tax_rate,
            tax_amount=p.tax_amount,
            line_total=p.line_total,
        )
        for p in pricing.lines
    )
    inventory_services.reserve_for_order(
        order, [(p.offer_id, p.quantity * p.unit_factor) for p in pricing.lines], actor=user
    )
    OrderStatusHistory.objects.create(order=order, from_status="", to_status=O.PENDING_PAYMENT, actor=user)
    quote.consumed_at = now
    quote.save(update_fields=["consumed_at"])
    cart.is_active = False
    cart.save(update_fields=["is_active", "updated_at"])
    record_audit(user, "order.created", order, {"total": str(order.total)})
    bind_order(order.pk)
    logger.info("order created", extra={"order_id": str(order.pk), "total": str(order.total)})
    return order


# --- Estados ----------------------------------------------------------------
ALLOWED_TRANSITIONS = {
    O.PENDING_PAYMENT: {O.PAID, O.CANCELLED, O.PAYMENT_REVIEW},
    O.PAID: {O.PREPARING, O.CANCELLED, O.PAYMENT_REVIEW},
    O.PREPARING: {O.OUT_FOR_DELIVERY, O.CANCELLED},
    O.OUT_FOR_DELIVERY: {O.DELIVERED},
    O.DELIVERED: set(),
    O.CANCELLED: {O.PAYMENT_REVIEW},  # solo pago tardío
    O.PAYMENT_REVIEW: {O.PAID, O.CANCELLED},
}


@transaction.atomic
def transition_order(order_id, to_status, actor=None, reason="") -> Order:
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.status == to_status:
        return order
    if to_status not in ALLOWED_TRANSITIONS[order.status]:
        raise ConflictError(
            "Transición de pedido no permitida.",
            code="invalid_transition",
            details={"from": order.status, "to": to_status},
        )
    previous = order.status
    order.status = to_status
    now = timezone.now()
    if to_status == O.PAID:
        order.paid_at = order.paid_at or now
    if to_status == O.CANCELLED:
        order.cancelled_at = now
        order.cancel_reason = reason[:255]
    order.save()
    OrderStatusHistory.objects.create(
        order=order, from_status=previous, to_status=to_status, actor=actor, reason=reason[:255]
    )
    record_audit(actor, "order.status_changed", order, {"from": previous, "to": to_status})
    bind_order(order.pk)
    logger.info("order status changed", extra={"order_id": str(order.pk), "from": previous, "to": to_status})
    return order


@transaction.atomic
def mark_order_paid(order_id, actor=None) -> Order:
    """Pago confirmado de forma auténtica: reserva -> salida de inventario, entrega y preparación."""
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.status not in (O.PENDING_PAYMENT, O.PAYMENT_REVIEW):
        return order
    inventory_services.consume_reservation(order, actor)
    order = transition_order(order.pk, O.PAID, actor, "payment confirmed")
    delivery_services.create_for_order(order)
    order = transition_order(order.pk, O.PREPARING, actor, "auto: preparation started")
    from .tasks import send_order_notification

    enqueue_on_commit(send_order_notification, str(order.pk), "paid")
    return order


def _expire_open_payments(order) -> None:
    from apps.payments.models import PaymentAttempt

    PaymentAttempt.objects.filter(
        order=order, status__in=[PaymentAttempt.Status.CREATED, PaymentAttempt.Status.PENDING]
    ).update(status=PaymentAttempt.Status.EXPIRED, updated_at=timezone.now())


def _has_confirmed_payment(order) -> bool:
    from apps.payments.models import PaymentAttempt

    return PaymentAttempt.objects.filter(order=order, status=PaymentAttempt.Status.SUCCEEDED).exists()


@transaction.atomic
def cancel_order(order_id, actor=None, reason="", *, by_customer=False) -> Order:
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.status == O.CANCELLED:
        return order
    if by_customer:
        if order.status != O.PENDING_PAYMENT:
            raise ConflictError(
                "Un pedido pagado no se cancela automáticamente; contacte a soporte.",
                code="cancellation_not_allowed",
            )
    elif order.status not in (O.PENDING_PAYMENT, O.PAID, O.PREPARING, O.PAYMENT_REVIEW):
        raise ConflictError("El pedido ya no puede cancelarse.", code="cancellation_not_allowed")
    if not by_customer and not reason.strip():
        raise DomainError("Indique el motivo de la cancelación.", code="reason_required")

    inventory_services.release_reservation(order, actor, reason or "order cancelled")
    inventory_services.return_stock(order, actor, reason or "order cancelled")
    paid = _has_confirmed_payment(order)
    _expire_open_payments(order)
    delivery_services.cancel_for_order(order, actor, reason or "order cancelled")
    order = transition_order(order.pk, O.CANCELLED, actor, reason or "cancelled by customer")
    if paid:
        order.refund_status = Order.RefundStatus.PENDING
        order.save(update_fields=["refund_status", "updated_at"])
        record_audit(actor, "order.refund_required", order)
    return order


def expire_order(order_id) -> bool:
    """Reconcilia con el proveedor de pago y, si sigue sin pago, cancela y libera reservas."""
    from apps.payments import services as payment_services

    payment_services.reconcile_order_payments(order_id)
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order_id)
        if order.status != O.PENDING_PAYMENT or order.payment_expires_at > timezone.now():
            return False
        cancel_order(order.pk, None, "payment expired")
        return True


def expire_unpaid_orders(batch: int = 200) -> int:
    ids = list(
        Order.objects.filter(status=O.PENDING_PAYMENT, payment_expires_at__lte=timezone.now())
        .order_by("payment_expires_at")
        .values_list("pk", flat=True)[:batch]
    )
    count = 0
    for order_id in ids:
        try:
            count += int(expire_order(order_id))
        except Exception:
            logger.exception("order expiry failed", extra={"order_id": str(order_id)})
    return count


@transaction.atomic
def resolve_payment_review(order_id, actor, accept: bool, reason: str = "") -> Order:
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.status != O.PAYMENT_REVIEW:
        raise ConflictError("El pedido no está en revisión de pago.", code="invalid_state")
    if not accept:
        return cancel_order(order.pk, actor, reason or "payment review rejected")
    if not _has_confirmed_payment(order):
        raise ConflictError("No hay un pago confirmado para aceptar.", code="no_confirmed_payment")
    if order.stock_movements.filter(movement_type="RELEASE").exists():
        raise ConflictError(
            "El stock ya fue liberado; cancele el pedido y gestione la devolución.", code="stock_released"
        )
    return mark_order_paid(order.pk, actor)
