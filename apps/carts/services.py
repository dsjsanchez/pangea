from dataclasses import dataclass, field
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction

from apps.catalog.models import Offer
from apps.common.exceptions import ConflictError, DomainError

from .models import Cart, CartItem


def get_active_cart(user) -> Cart:
    try:
        with transaction.atomic():
            cart, _ = Cart.objects.get_or_create(user=user, is_active=True)
    except IntegrityError:  # carrera con otra petición del mismo usuario
        cart = Cart.objects.get(user=user, is_active=True)
    return cart


@dataclass
class CartLine:
    item: CartItem
    offer: Offer
    issues: list[str] = field(default_factory=list)

    @property
    def unit_price(self) -> Decimal:
        return self.offer.price

    @property
    def line_total(self) -> Decimal:
        return self.offer.price * self.item.quantity


def load_lines(cart: Cart) -> list[CartLine]:
    """Líneas del carrito con precios y disponibilidad vigentes (nunca los enviados por el cliente)."""
    items = list(cart.items.all().order_by("id"))
    offers = (
        Offer.objects.with_effective_availability()
        .select_related("store", "product", "inventory")
        .in_bulk([i.offer_id for i in items])
    )
    lines = []
    for item in items:
        offer = offers[item.offer_id]
        line = CartLine(item=item, offer=offer)
        if (
            offer.store.status != "ACTIVE"
            or offer.product.status != "ACTIVE"
            or offer.effective_availability == "UNAVAILABLE"
        ):
            line.issues.append("unavailable")
        elif offer.store.is_own and item.quantity > offer.inventory.available:
            line.issues.append("insufficient_stock")
        lines.append(line)
    return lines


def _purchasable_offer(offer_id: int) -> Offer:
    offer = (
        Offer.objects.purchasable().select_related("store", "product").filter(pk=offer_id).first()
    )
    if offer is None:
        raise DomainError("La oferta no existe o no está disponible.", code="offer_unavailable")
    return offer


def _check_quantity(offer: Offer, quantity: int) -> None:
    if quantity < 1 or quantity > settings.CART_MAX_ITEM_QUANTITY:
        raise DomainError(
            f"La cantidad debe estar entre 1 y {settings.CART_MAX_ITEM_QUANTITY}.", code="invalid_quantity"
        )
    if offer.store.is_own:
        inv = offer.inventory  # una oferta propia sin inventario no es "purchasable"
        if quantity > inv.available:
            raise ConflictError(
                "Stock insuficiente.", code="insufficient_stock", details={"available": max(inv.available, 0)}
            )


@transaction.atomic
def add_item(user, offer_id: int, quantity: int) -> CartItem:
    offer = _purchasable_offer(offer_id)
    cart = Cart.objects.select_for_update().get(pk=get_active_cart(user).pk)
    item = CartItem.objects.filter(cart=cart, offer=offer).first()
    new_qty = (item.quantity if item else 0) + quantity
    _check_quantity(offer, new_qty)
    if item:
        item.quantity = new_qty
        item.save(update_fields=["quantity", "updated_at"])
    else:
        item = CartItem.objects.create(cart=cart, offer=offer, quantity=new_qty)
    return item


@transaction.atomic
def set_quantity(item: CartItem, quantity: int) -> CartItem:
    offer = _purchasable_offer(item.offer_id)
    _check_quantity(offer, quantity)
    item.quantity = quantity
    item.save(update_fields=["quantity", "updated_at"])
    return item
