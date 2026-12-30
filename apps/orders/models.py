import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class Quote(models.Model):
    """Cotización vigente: congela precios, impuestos y tarifa de entrega hasta `expires_at`."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quotes")
    market = models.ForeignKey("catalog.Market", null=True, on_delete=models.PROTECT, related_name="quotes")
    address = models.ForeignKey("accounts.Address", on_delete=models.CASCADE, related_name="+")
    fingerprint = models.CharField(max_length=64)
    lines = models.JSONField(default=list)
    currency = models.CharField(max_length=3, default="USD")
    subtotal = models.DecimalField(max_digits=14, decimal_places=2)
    tax_total = models.DecimalField(max_digits=14, decimal_places=2)
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2)
    delivery_truck_surcharge = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    delivery_requires_truck = models.BooleanField(default=False)
    total = models.DecimalField(max_digits=14, decimal_places=2)
    delivery_zone = models.CharField(max_length=120, blank=True)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "-created_at"])]


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = "PENDING_PAYMENT", "Pendiente de pago"
        PAID = "PAID", "Pagado"
        PREPARING = "PREPARING", "En preparación"
        OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY", "En camino"
        DELIVERED = "DELIVERED", "Entregado"
        CANCELLED = "CANCELLED", "Cancelado"
        PAYMENT_REVIEW = "PAYMENT_REVIEW", "Pago en revisión"

    class RefundStatus(models.TextChoices):
        NONE = "NONE", "Sin devolución"
        PENDING = "PENDING", "Devolución pendiente"
        REFUNDED = "REFUNDED", "Devuelto"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    market = models.ForeignKey("catalog.Market", null=True, on_delete=models.PROTECT, related_name="orders")
    market_name = models.CharField(max_length=120, blank=True, default="")
    idempotency_key = models.CharField(max_length=64)
    request_hash = models.CharField(max_length=64)
    quote = models.OneToOneField(Quote, null=True, blank=True, on_delete=models.SET_NULL, related_name="order")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING_PAYMENT, db_index=True)
    currency = models.CharField(max_length=3, default="USD")
    subtotal = models.DecimalField(max_digits=14, decimal_places=2)
    tax_total = models.DecimalField(max_digits=14, decimal_places=2)
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2)
    delivery_truck_surcharge = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    delivery_requires_truck = models.BooleanField(default=False)
    total = models.DecimalField(max_digits=14, decimal_places=2)

    # Snapshot de la dirección (inmutable respecto a cambios posteriores de la libreta de direcciones).
    shipping_address_line = models.CharField(max_length=255)
    shipping_city = models.CharField(max_length=100)
    shipping_reference = models.CharField(max_length=255, blank=True)
    shipping_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    shipping_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    delivery_zone = models.CharField(max_length=120, blank=True)

    refund_status = models.CharField(max_length=10, choices=RefundStatus.choices, default=RefundStatus.NONE)
    payment_expires_at = models.DateTimeField()
    paid_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "idempotency_key"], name="order_user_idempotency_unique"),
            models.CheckConstraint(condition=Q(total__gte=0), name="order_total_non_negative"),
        ]
        indexes = [
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["status", "payment_expires_at"]),
        ]

    def __str__(self):
        return f"Order {self.id} [{self.status}]"


class OrderItem(models.Model):
    """Snapshot inmutable de la línea al momento de la compra."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    offer = models.ForeignKey("catalog.Offer", null=True, on_delete=models.SET_NULL, related_name="+")
    product_name = models.CharField(max_length=255)
    product_sku = models.CharField(max_length=64)
    product_brand = models.CharField(max_length=120, blank=True)
    provider_name = models.CharField(max_length=120, help_text="Nombre del proveedor que surtió esta línea.")
    unit = models.CharField(max_length=32, blank=True, help_text="Nombre de la unidad de venta (snapshot).")
    unit_factor = models.PositiveIntegerField(
        default=1, help_text="Equivalencia en unidades base de inventario consumidas por unidad vendida (snapshot)."
    )
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=4, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2)
    line_total = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ["id"]
        constraints = [models.CheckConstraint(condition=Q(quantity__gt=0), name="orderitem_quantity_positive")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("OrderItem es un snapshot inmutable.")
        super().save(*args, **kwargs)


class OrderStatusHistory(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="history")
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name_plural = "order status history"
