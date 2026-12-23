from dataclasses import dataclass, field
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction

from apps.catalog.models import Offer, ProductUnit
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
    unit_price: Decimal | None = None
    issues: list[str] = field(default_factory=list)

    @property
    def line_total(self) -> Decimal:
        return (self.unit_price or Decimal("0")) * self.item.quantity


def load_lines(cart: Cart) -> list[CartLine]:
    """Líneas del carrito con precios y disponibilidad vigentes (nunca los enviados por el cliente)."""
    items = list(cart.items.all().select_related("product_unit__sale_unit").order_by("id"))
    offers = (
        Offer.objects.with_available_stock()
        .select_related("store", "product", "inventory")
        .prefetch_related("unit_prices")
        .in_bulk([i.offer_id for i in items])
    )
    lines = []
    for item in items:
        offer = offers[item.offer_id]
        line = CartLine(item=item, offer=offer)
        unit_price = next(
            (up for up in offer.unit_prices.all() if up.product_unit_id == item.product_unit_id), None
        )
        factor = item.product_unit.sale_unit.factor
        if (
            offer.store.status != "ACTIVE"
            or offer.product.status != "ACTIVE"
            or not offer.is_active
            or not item.product_unit.is_active
            or unit_price is None
            or not unit_price.is_active
        ):
            line.issues.append("unavailable")
        elif item.quantity * factor > offer.inventory.available:
            line.issues.append("insufficient_stock")
        line.unit_price = unit_price.price if unit_price else None
        lines.append(line)
    return lines


def _purchasable_offer(offer_id: int) -> Offer:
    offer = (
        Offer.objects.purchasable().select_related("store", "product").filter(pk=offer_id).first()
    )
    if offer is None:
        raise DomainError("La oferta no existe o no está disponible.", code="offer_unavailable")
    return offer


def _purchasable_unit_price(offer: Offer, product_unit_id: int):
    product_unit = ProductUnit.objects.filter(
        pk=product_unit_id, product_id=offer.product_id, is_active=True
    ).first()
    if product_unit is None:
        raise DomainError("Esa unidad de venta no está disponible para este producto.", code="unit_unavailable")
    unit_price = offer.unit_prices.filter(product_unit=product_unit, is_active=True).first()
    if unit_price is None:
        raise DomainError("El proveedor todavía no fijó precio para esa unidad.", code="price_unavailable")
    return product_unit, unit_price


def _check_quantity(offer: Offer, factor: int, quantity: int) -> None:
    if quantity < 1 or quantity > settings.CART_MAX_ITEM_QUANTITY:
        raise DomainError(
            f"La cantidad debe estar entre 1 y {settings.CART_MAX_ITEM_QUANTITY}.", code="invalid_quantity"
        )
    inv = offer.inventory  # una oferta sin inventario no es "purchasable"
    if quantity * factor > inv.available:
        raise ConflictError(
            "Stock insuficiente.",
            code="insufficient_stock",
            details={"available": max(inv.available // factor, 0)},
        )


@transaction.atomic
def add_item(user, offer_id: int, product_unit_id: int, quantity: int) -> CartItem:
    offer = _purchasable_offer(offer_id)
    product_unit, _ = _purchasable_unit_price(offer, product_unit_id)
    cart = Cart.objects.select_for_update().get(pk=get_active_cart(user).pk)
    item = CartItem.objects.filter(cart=cart, offer=offer, product_unit=product_unit).first()
    new_qty = (item.quantity if item else 0) + quantity
    _check_quantity(offer, product_unit.sale_unit.factor, new_qty)
    if item:
        item.quantity = new_qty
        item.save(update_fields=["quantity", "updated_at"])
    else:
        item = CartItem.objects.create(cart=cart, offer=offer, product_unit=product_unit, quantity=new_qty)
    return item


@transaction.atomic
def set_quantity(item: CartItem, quantity: int) -> CartItem:
    offer = _purchasable_offer(item.offer_id)
    _check_quantity(offer, item.product_unit.sale_unit.factor, quantity)
    item.quantity = quantity
    item.save(update_fields=["quantity", "updated_at"])
    return item
