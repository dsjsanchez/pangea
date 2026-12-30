from decimal import Decimal

from django.db import transaction

from apps.common.audit import record_audit

from .models import Market, MarketProductSelection, Offer, OfferUnitPrice, PriceHistory, ProductUnit, SaleUnit

DEFAULT_SALE_UNIT_SLUG = "unidad"


def get_default_sale_unit() -> SaleUnit:
    """Unidad de venta por defecto ("Unidad", factor=1); se autocrea si todavía no existe.

    El catálogo de unidades lo administra el administrador, pero todo producto nuevo nace con
    esta unidad asignada para que el proveedor pueda fijar un precio de inmediato; el administrador
    puede luego sumarle otras unidades (ver ProductUnit) durante la revisión."""
    unit, _ = SaleUnit.objects.get_or_create(
        slug=DEFAULT_SALE_UNIT_SLUG, defaults={"name": "Unidad", "factor": 1}
    )
    return unit


def set_offer_unit_price(offer: Offer, product_unit: ProductUnit, new_price: Decimal, source: str, actor=None) -> bool:
    """Crea o actualiza el precio de la oferta para una unidad de venta. Devuelve True si hubo cambio."""
    new_price = Decimal(new_price).quantize(Decimal("0.01"))
    with transaction.atomic():
        existing = OfferUnitPrice.objects.select_for_update().filter(offer=offer, product_unit=product_unit).first()
        if existing is None:
            unit_price = OfferUnitPrice.objects.create(offer=offer, product_unit=product_unit, price=new_price)
            PriceHistory.objects.create(offer_unit_price=unit_price, old_price=None, new_price=new_price, source=source)
            changed = True
        elif existing.price != new_price:
            PriceHistory.objects.create(
                offer_unit_price=existing, old_price=existing.price, new_price=new_price, source=source
            )
            existing.price = new_price
            existing.save(update_fields=["price", "updated_at"])
            changed = True
        else:
            changed = False
    if changed:
        record_audit(actor, "offer.price_changed", offer, {"source": source, "product_unit_id": product_unit.pk})
    return changed


def log_price_change(offer_unit_price: OfferUnitPrice, old_price, new_price, source: str, actor=None) -> None:
    """Para cambios ya persistidos por otro camino (p. ej. edición en admin)."""
    PriceHistory.objects.create(offer_unit_price=offer_unit_price, old_price=old_price, new_price=new_price, source=source)
    record_audit(actor, "offer.price_changed", offer_unit_price.offer, {"source": source})


@transaction.atomic
def select_offer_for_product(product, offer, market: Market, actor=None) -> None:
    """Decisión del administrador: qué oferta ve el cliente para un producto en un mercado."""
    if offer is not None and offer.product_id != product.pk:
        raise ValueError("La oferta no pertenece a este producto.")
    if offer is not None and offer.store.market_id != market.pk:
        raise ValueError("El proveedor de la oferta no está asignado a este mercado.")
    if offer is None:
        MarketProductSelection.objects.filter(product=product, market=market).delete()
    else:
        MarketProductSelection.objects.update_or_create(
            product=product,
            market=market,
            defaults={"offer": offer},
        )
    product.is_provisional = not product.market_selections.exists()
    product.save(update_fields=["is_provisional", "updated_at"])
    record_audit(
        actor,
        "product.market_offer_selected",
        product,
        {"market_id": market.pk, "offer_id": offer.pk if offer else None},
    )
