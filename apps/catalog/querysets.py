from django.db import models
from django.db.models import Case, F, Q, Value, When


class OfferQuerySet(models.QuerySet):
    def with_effective_availability(self):
        """Ofertas propias: disponibilidad derivada del inventario. Externas: la reportada por la fuente."""
        return self.annotate(
            effective_availability=Case(
                When(
                    store__store_type="OWN",
                    then=Case(
                        When(
                            inventory__stock_on_hand__gt=F("inventory__reserved"),
                            then=Value("AVAILABLE"),
                        ),
                        default=Value("UNAVAILABLE"),
                        output_field=models.CharField(),
                    ),
                ),
                default=F("availability"),
                output_field=models.CharField(),
            )
        )

    def visible(self):
        """Ofertas expuestas públicamente."""
        return self.filter(
            store__status="ACTIVE", product__status="ACTIVE"
        ).with_effective_availability()

    def listed(self):
        """Como visible() pero sin unir con Product (el listado ya filtra productos activos aparte)."""
        return self.filter(store__status="ACTIVE").with_effective_availability()

    def purchasable(self):
        return self.visible().exclude(effective_availability="UNAVAILABLE")


def offer_filter_q(*, store=None, min_price=None, max_price=None, availability=None) -> Q:
    """Condición sobre una oferta anotada; reutilizada para filtrar y para min_price."""
    q = Q()
    if store is not None:
        q &= Q(store_id=store.pk)
    if min_price is not None:
        q &= Q(price__gte=min_price)
    if max_price is not None:
        q &= Q(price__lte=max_price)
    if availability:
        q &= Q(effective_availability=availability)
    return q
