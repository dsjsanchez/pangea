from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from apps.common.audit import record_audit
from apps.common.exceptions import ConflictError, DomainError

from .models import Delivery, DeliveryDistanceTier, DeliveryEvent, DeliveryPricing, DeliveryZone
from .routes import compute_route_distance, coordinates

S = Delivery.Status

TRANSITIONS = {
    S.PENDING: {S.ASSIGNED, S.CANCELLED},
    S.ASSIGNED: {S.PICKED_UP, S.FAILED, S.CANCELLED, S.PENDING},
    S.PICKED_UP: {S.DELIVERED, S.FAILED},
    S.FAILED: {S.ASSIGNED, S.CANCELLED},
    S.DELIVERED: set(),
    S.CANCELLED: set(),
}


def prepare_route(market, address):
    pricing = DeliveryPricing.objects.get(pk=1)
    if pricing.method == DeliveryPricing.Method.LEGACY:
        return None
    if pricing.method == DeliveryPricing.Method.PER_KM and pricing.price_per_km <= 0:
        raise DomainError("El administrador debe configurar la tarifa por kilómetro.", code="delivery_rate_missing")
    if pricing.method == DeliveryPricing.Method.RANGES and not DeliveryDistanceTier.objects.exists():
        raise DomainError("El administrador debe configurar los rangos de entrega.", code="delivery_rate_missing")
    return compute_route_distance(market, address)


def compute_delivery_fee(address, market, subtotal, route) -> tuple[Decimal, str, Decimal, bool]:
    pricing = DeliveryPricing.objects.get(pk=1)
    if pricing.method == DeliveryPricing.Method.LEGACY:
        zone = DeliveryZone.objects.filter(is_active=True, city__iexact=address.city.strip()).first()
        if zone:
            fee, zone_name = zone.fee, zone.name
        elif settings.DELIVERY_REQUIRE_ZONE:
            raise DomainError("No hay cobertura de entrega para esta dirección.", code="delivery_not_available")
        else:
            fee, zone_name = settings.DELIVERY_FIXED_FEE, ""
    else:
        if route is None or (route.origin, route.destination) != coordinates(market, address):
            raise ConflictError("La ubicación o la tarifa cambió; solicita una nueva cotización.", code="quote_outdated")
        km = Decimal(route.meters) / Decimal("1000")
        if pricing.method == DeliveryPricing.Method.PER_KM:
            if pricing.price_per_km <= 0:
                raise DomainError("El administrador debe configurar la tarifa por kilómetro.", code="delivery_rate_missing")
            fee = (km * pricing.price_per_km).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            tier = DeliveryDistanceTier.objects.filter(max_km__gt=km).order_by("max_km").first()
            if tier is None:
                raise DomainError("No hay tarifa de entrega configurada para esta distancia.", code="delivery_not_available")
            fee = tier.fee
        zone_name = ""
    requires_truck = subtotal >= Decimal("500")
    truck_surcharge = pricing.truck_surcharge if requires_truck else Decimal("0.00")
    fee += truck_surcharge
    if fee >= Decimal("1000000"):
        raise DomainError("La tarifa de entrega supera el máximo permitido.", code="delivery_fee_too_high")
    return fee, zone_name, truck_surcharge, requires_truck


def _event(delivery, status="", note="", actor=None, kind=DeliveryEvent.Kind.STATUS):
    return DeliveryEvent.objects.create(delivery=delivery, kind=kind, status=status, note=note, actor=actor)


@transaction.atomic
def create_for_order(order) -> Delivery:
    delivery, created = Delivery.objects.get_or_create(order=order, defaults={"fee": order.delivery_fee})
    if created:
        _event(delivery, S.PENDING, "created after payment")
    return delivery


def _lock(delivery_id):
    from apps.orders.models import Order

    order_id = Delivery.objects.values_list("order_id", flat=True).get(pk=delivery_id)
    order = Order.objects.select_for_update().get(pk=order_id)  # mismo orden de bloqueo que pedidos
    delivery = Delivery.objects.select_for_update().get(pk=delivery_id)
    return order, delivery


@transaction.atomic
def assign_courier(delivery_id, courier, actor=None) -> Delivery:
    order, delivery = _lock(delivery_id)
    if delivery.status not in (S.PENDING, S.ASSIGNED, S.FAILED):
        raise ConflictError("La entrega no admite asignación en su estado actual.", code="invalid_transition")
    if not (courier.is_active and courier.groups.filter(name="Courier").exists()):
        raise DomainError("El usuario no es un repartidor activo.", code="invalid_courier")
    delivery.courier = courier
    delivery.status = S.ASSIGNED
    delivery.assigned_at = timezone.now()
    delivery.save(update_fields=["courier", "status", "assigned_at", "updated_at"])
    _event(delivery, S.ASSIGNED, f"courier={courier.pk}", actor)
    record_audit(actor, "delivery.assigned", delivery, {"courier_id": courier.pk})
    return delivery


@transaction.atomic
def transition_delivery(delivery_id, to_status, actor=None, note="") -> Delivery:
    from apps.orders import services as order_services
    from apps.orders.models import Order

    order, delivery = _lock(delivery_id)
    if delivery.status == to_status:
        return delivery
    if to_status not in TRANSITIONS[delivery.status]:
        raise ConflictError(
            "Transición de entrega no permitida.",
            code="invalid_transition",
            details={"from": delivery.status, "to": to_status},
        )
    now = timezone.now()
    if to_status == S.PICKED_UP:
        if order.status not in (Order.Status.PREPARING, Order.Status.OUT_FOR_DELIVERY):
            raise ConflictError("El pedido aún no está listo para salir.", code="order_not_ready")
        delivery.picked_up_at = now
        if order.status == Order.Status.PREPARING:
            order_services.transition_order(order.pk, Order.Status.OUT_FOR_DELIVERY, actor, "delivery picked up")
    elif to_status == S.DELIVERED:
        delivery.delivered_at = now
        order_services.transition_order(order.pk, Order.Status.DELIVERED, actor, "delivered")
    elif to_status == S.PENDING:
        delivery.courier = None
    delivery.status = to_status
    delivery.save()
    _event(delivery, to_status, note, actor)
    record_audit(actor, f"delivery.{to_status.lower()}", delivery)
    return delivery


@transaction.atomic
def add_incident(delivery_id, note: str, actor=None) -> DeliveryEvent:
    delivery = Delivery.objects.select_for_update().get(pk=delivery_id)
    record_audit(actor, "delivery.incident", delivery)
    return _event(delivery, delivery.status, note, actor, kind=DeliveryEvent.Kind.INCIDENT)


def cancel_for_order(order, actor=None, reason="order cancelled") -> None:
    delivery = Delivery.objects.filter(order=order).first()
    if delivery and delivery.status not in (S.DELIVERED, S.CANCELLED):
        delivery = Delivery.objects.select_for_update().get(pk=delivery.pk)
        delivery.status = S.CANCELLED
        delivery.save(update_fields=["status", "updated_at"])
        _event(delivery, S.CANCELLED, reason, actor)


def couriers():
    return get_user_model().objects.filter(is_active=True, groups__name="Courier")
