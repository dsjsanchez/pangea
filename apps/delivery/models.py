from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class DeliveryZone(models.Model):
    name = models.CharField(max_length=120, unique=True)
    city = models.CharField(max_length=100, help_text="Coincidencia exacta (sin distinguir mayúsculas) con la ciudad de la dirección.")
    fee = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.fee})"


class Delivery(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pendiente"
        ASSIGNED = "ASSIGNED", "Asignada"
        PICKED_UP = "PICKED_UP", "Recogida"
        DELIVERED = "DELIVERED", "Entregada"
        FAILED = "FAILED", "Fallida"
        CANCELLED = "CANCELLED", "Cancelada"

    order = models.OneToOneField("orders.Order", on_delete=models.PROTECT, related_name="delivery")
    courier = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="deliveries"
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    fee = models.DecimalField(max_digits=8, decimal_places=2)
    assigned_at = models.DateTimeField(null=True, blank=True)
    picked_up_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "deliveries"
        constraints = [
            models.CheckConstraint(
                condition=~Q(status__in=["ASSIGNED", "PICKED_UP"]) | Q(courier__isnull=False),
                name="delivery_assigned_requires_courier",
            )
        ]


class DeliveryEvent(models.Model):
    class Kind(models.TextChoices):
        STATUS = "STATUS", "Cambio de estado"
        INCIDENT = "INCIDENT", "Incidencia"

    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.STATUS)
    status = models.CharField(max_length=10, blank=True)
    note = models.TextField(blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
