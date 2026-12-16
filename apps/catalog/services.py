from decimal import Decimal

from django.db import transaction

from apps.common.audit import record_audit

from .models import Offer, PriceHistory


def set_offer_price(offer: Offer, new_price: Decimal, source: str, actor=None) -> bool:
    """Actualiza el precio y registra historial solo si cambió. Devuelve True si hubo cambio."""
    with transaction.atomic():
        locked = Offer.objects.select_for_update().get(pk=offer.pk)
        new_price = Decimal(new_price).quantize(Decimal("0.01"))
        if locked.price == new_price:
            return False
        PriceHistory.objects.create(offer=locked, old_price=locked.price, new_price=new_price, source=source)
        locked.price = new_price
        locked.save(update_fields=["price", "updated_at"])
    offer.price = new_price
    record_audit(actor, "offer.price_changed", locked, {"source": source})
    return True


def log_price_change(offer: Offer, old_price, new_price, source: str, actor=None) -> None:
    """Para cambios ya persistidos por otro camino (p. ej. edición en admin)."""
    PriceHistory.objects.create(offer=offer, old_price=old_price, new_price=new_price, source=source)
    record_audit(actor, "offer.price_changed", offer, {"source": source})


@transaction.atomic
def select_offer_for_product(product, offer, actor=None) -> None:
    """Decisión del administrador: qué oferta (proveedor + precio) ve el cliente para este producto."""
    if offer is not None and offer.product_id != product.pk:
        raise ValueError("La oferta no pertenece a este producto.")
    product.selected_offer = offer
    product.is_provisional = False
    product.save(update_fields=["selected_offer", "is_provisional", "updated_at"])
    record_audit(actor, "product.offer_selected", product, {"offer_id": offer.pk if offer else None})
