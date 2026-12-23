from django.db import models
from django.db.models import F


class OfferQuerySet(models.QuerySet):
    def with_available_stock(self):
        """Anota el stock disponible real (stock_on_hand - reserved) de cada oferta."""
        return self.annotate(available_stock=F("inventory__stock_on_hand") - F("inventory__reserved"))

    def visible(self):
        """Ofertas activas de proveedores y productos activos (para uso administrativo/interno)."""
        return self.filter(is_active=True, store__status="ACTIVE", product__status="ACTIVE")

    def purchasable(self):
        """Ofertas que un cliente puede comprar ahora mismo (con stock real)."""
        return self.visible().with_available_stock().filter(available_stock__gt=0)
