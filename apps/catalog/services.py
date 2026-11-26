from decimal import Decimal

from django.db import transaction

from apps.common.audit import record_audit

from .models import Offer, PriceHistory, Store


def get_own_store() -> Store:
    store = Store.objects.filter(store_type=Store.Type.OWN).first()
    if store is None:
        store = Store.objects.create(name="Tienda propia", slug="tienda-propia", store_type=Store.Type.OWN)
    return store


@transaction.atomic
def set_offer_price(offer: Offer, new_price: Decimal, source: str, actor=None) -> bool:
    """Actualiza el precio y registra historial solo si cambió. Devuelve True si hubo cambio."""
    locked = Offer.objects.select_for_update().get(pk=offer.pk)
    new_price = Decimal(new_price).quantize(Decimal("0.01"))
    if locked.price == new_price:
        return False
    PriceHistory.objects.create(offer=locked, old_price=locked.price, new_price=new_price, source=source)
    locked.price = new_price
    locked.save(update_fields=["price"])
    offer.price = new_price
    record_audit(actor, "offer.price_changed", locked, {"source": source})
    return True


def log_price_change(offer: Offer, old_price, new_price, source: str, actor=None) -> None:
    """Para cambios ya persistidos por otro camino (p. ej. edición en admin)."""
    PriceHistory.objects.create(offer=offer, old_price=old_price, new_price=new_price, source=source)
    record_audit(actor, "offer.price_changed", offer, {"source": source})
