from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Inventory(models.Model):
    """Stock físico solo para ofertas de la tienda propia."""

    offer = models.OneToOneField("catalog.Offer", on_delete=models.CASCADE, related_name="inventory")
    stock_on_hand = models.PositiveIntegerField(default=0)
    reserved = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "inventories"
        constraints = [
            models.CheckConstraint(condition=Q(stock_on_hand__gte=0), name="inventory_stock_non_negative"),
            models.CheckConstraint(condition=Q(reserved__gte=0), name="inventory_reserved_non_negative"),
            models.CheckConstraint(
                condition=Q(reserved__lte=F("stock_on_hand")), name="inventory_reserved_lte_stock"
            ),
        ]

    @property
    def available(self) -> int:
        return self.stock_on_hand - self.reserved

    def __str__(self):
        return f"Inventory(offer={self.offer_id}, stock={self.stock_on_hand}, reserved={self.reserved})"


class StockMovement(models.Model):
    """Libro de movimientos. Los unique por (pedido, inventario, tipo) hacen idempotentes las operaciones."""

    class Type(models.TextChoices):
        RESERVE = "RESERVE", "Reserva"
        RELEASE = "RELEASE", "Liberación"
        CONSUME = "CONSUME", "Salida"
        RETURN = "RETURN", "Reingreso"
        ADJUST = "ADJUST", "Ajuste"

    inventory = models.ForeignKey(Inventory, on_delete=models.CASCADE, related_name="movements")
    movement_type = models.CharField(max_length=10, choices=Type.choices)
    quantity = models.IntegerField(help_text="Positivo; en ADJUST es el delta con signo.")
    order = models.ForeignKey(
        "orders.Order", null=True, blank=True, on_delete=models.SET_NULL, related_name="stock_movements"
    )
    stock_after = models.PositiveIntegerField()
    reserved_after = models.PositiveIntegerField()
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "inventory", "movement_type"],
                condition=Q(order__isnull=False),
                name="stockmovement_order_inventory_type_unique",
            )
        ]
        indexes = [models.Index(fields=["inventory", "-created_at"])]
