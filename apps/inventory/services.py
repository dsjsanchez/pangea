"""Operaciones de stock. Deben ejecutarse dentro de una transacción; bloquean filas en orden de oferta."""

from django.db import transaction

from apps.common.exceptions import ConflictError

from .models import Inventory, StockMovement

T = StockMovement.Type


def _lock(offer_ids=None, inventory_ids=None) -> dict[int, Inventory]:
    qs = Inventory.objects.select_for_update()
    if offer_ids is not None:
        qs = qs.filter(offer_id__in=offer_ids)
    if inventory_ids is not None:
        qs = qs.filter(pk__in=inventory_ids)
    return {inv.pk: inv for inv in qs.order_by("pk")}


def _move(inv: Inventory, movement_type, quantity, *, order=None, actor=None, reason=""):
    inv.save(update_fields=["stock_on_hand", "reserved", "updated_at"])
    return StockMovement.objects.create(
        inventory=inv,
        movement_type=movement_type,
        quantity=quantity,
        order=order,
        stock_after=inv.stock_on_hand,
        reserved_after=inv.reserved,
        actor=actor,
        reason=reason,
    )


@transaction.atomic
def reserve_for_order(order, lines: list[tuple[int, int]], actor=None) -> None:
    """lines: [(offer_id, quantity)] solo de ofertas propias. Todo o nada."""
    if not lines:
        return
    by_offer = {inv.offer_id: inv for inv in _lock(offer_ids=[o for o, _ in lines]).values()}
    for offer_id, qty in sorted(lines):
        inv = by_offer.get(offer_id)
        if inv is None:
            raise ConflictError(
                "Producto sin inventario disponible.", code="insufficient_stock", details={"offer_id": offer_id}
            )
        if inv.available < qty:
            raise ConflictError(
                "Stock insuficiente.",
                code="insufficient_stock",
                details={"offer_id": offer_id, "available": max(inv.available, 0)},
            )
        inv.reserved += qty
        _move(inv, T.RESERVE, qty, order=order, actor=actor, reason="checkout")


def _order_state(order) -> dict[int, dict]:
    state: dict[int, dict] = {}
    for m in StockMovement.objects.filter(order=order).exclude(movement_type=T.ADJUST):
        entry = state.setdefault(m.inventory_id, {"types": set(), "qty": 0})
        entry["types"].add(m.movement_type)
        if m.movement_type == T.RESERVE:
            entry["qty"] = m.quantity
    return state


@transaction.atomic
def release_reservation(order, actor=None, reason="") -> int:
    state = {k: v for k, v in _order_state(order).items() if v["types"] == {T.RESERVE}}
    invs = _lock(inventory_ids=state.keys())
    for inv_id, entry in state.items():
        inv = invs[inv_id]
        inv.reserved -= entry["qty"]
        _move(inv, T.RELEASE, entry["qty"], order=order, actor=actor, reason=reason)
    return len(state)


@transaction.atomic
def consume_reservation(order, actor=None, reason="payment confirmed") -> int:
    state = {k: v for k, v in _order_state(order).items() if v["types"] == {T.RESERVE}}
    invs = _lock(inventory_ids=state.keys())
    for inv_id, entry in state.items():
        inv = invs[inv_id]
        inv.reserved -= entry["qty"]
        inv.stock_on_hand -= entry["qty"]
        _move(inv, T.CONSUME, entry["qty"], order=order, actor=actor, reason=reason)
    return len(state)


@transaction.atomic
def return_stock(order, actor=None, reason="") -> int:
    """Reingresa stock ya consumido (cancelación posterior al pago)."""
    state = {
        k: v for k, v in _order_state(order).items() if T.CONSUME in v["types"] and T.RETURN not in v["types"]
    }
    invs = _lock(inventory_ids=state.keys())
    for inv_id, entry in state.items():
        inv = invs[inv_id]
        inv.stock_on_hand += entry["qty"]
        _move(inv, T.RETURN, entry["qty"], order=order, actor=actor, reason=reason)
    return len(state)


@transaction.atomic
def adjust_stock(inventory: Inventory, delta: int, actor=None, reason="") -> Inventory:
    inv = _lock(inventory_ids=[inventory.pk])[inventory.pk]
    new_stock = inv.stock_on_hand + delta
    if new_stock < inv.reserved:
        raise ConflictError(
            "El ajuste dejaría el stock por debajo de lo reservado.",
            code="invalid_stock_adjustment",
            details={"reserved": inv.reserved},
        )
    inv.stock_on_hand = new_stock
    _move(inv, T.ADJUST, delta, actor=actor, reason=reason or "manual adjustment")
    inventory.stock_on_hand = inv.stock_on_hand
    return inv


@transaction.atomic
def set_stock(offer, target: int, actor=None, reason="") -> Inventory:
    inv, _ = Inventory.objects.get_or_create(offer=offer)
    delta = target - inv.stock_on_hand
    if delta == 0:
        return inv
    return adjust_stock(inv, delta, actor=actor, reason=reason)
