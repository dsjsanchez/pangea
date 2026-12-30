from django.conf import settings
from django.db import models
from django.db.models import Q


class Cart(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="carts")
    market = models.ForeignKey("catalog.Market", on_delete=models.PROTECT, related_name="carts")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user"], condition=Q(is_active=True), name="carts_one_active_per_user"
            )
        ]


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    offer = models.ForeignKey("catalog.Offer", on_delete=models.CASCADE, related_name="cart_items")
    product_unit = models.ForeignKey(
        "catalog.ProductUnit", on_delete=models.PROTECT, related_name="cart_items",
        help_text="Unidad de venta elegida (define el precio y el factor de stock consumido).",
    )
    quantity = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["cart", "offer", "product_unit"], name="cartitem_one_line_per_offer_unit"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="cartitem_quantity_positive"),
        ]
