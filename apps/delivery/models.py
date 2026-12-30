from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class DeliveryPricing(models.Model):
    class Method(models.TextChoices):
        LEGACY = "LEGACY", "Tarifa actual por zona"
        PER_KM = "PER_KM", "Por kilómetro recorrido"
        RANGES = "RANGES", "Por rangos de distancia"

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    method = models.CharField("Método de envío", max_length=10, choices=Method.choices, default=Method.LEGACY)
    price_per_km = models.DecimalField(
        "Precio por kilómetro (USD)", max_digits=8, decimal_places=2, default=0,
        validators=[MinValueValidator(0)],
    )
    truck_surcharge = models.DecimalField(
        "Recargo por camión (USD)", max_digits=8, decimal_places=2, default=0,
        validators=[MinValueValidator(0)],
        help_text="Se suma cuando el subtotal de productos es de al menos $500.",
    )

    class Meta:
        verbose_name = "configuración de envío"
        verbose_name_plural = "configuración de envío"
        constraints = [
            models.CheckConstraint(condition=Q(id=1), name="delivery_pricing_singleton"),
            models.CheckConstraint(condition=Q(price_per_km__gte=0), name="delivery_per_km_nonnegative"),
            models.CheckConstraint(condition=Q(truck_surcharge__gte=0), name="delivery_truck_nonnegative"),
            models.CheckConstraint(condition=Q(method__in=["LEGACY", "PER_KM", "RANGES"]), name="delivery_method_valid"),
        ]

    def __str__(self):
        return "Tarifas de envío"

    def clean(self):
        if self.method == self.Method.PER_KM and self.price_per_km <= 0:
            raise ValidationError({"price_per_km": "Configura una tarifa por kilómetro mayor que cero."})
        if self.method == self.Method.RANGES and not DeliveryDistanceTier.objects.exists():
            raise ValidationError({"method": "Agrega al menos un rango antes de activar este método."})


class DeliveryDistanceTier(models.Model):
    max_km = models.DecimalField(
        "Hasta menos de (km)", max_digits=9, decimal_places=3, unique=True,
        validators=[MinValueValidator(Decimal("0.001"))],
        help_text="El rango inicia en el límite anterior, inclusive; este límite no se incluye.",
    )
    fee = models.DecimalField(
        "Tarifa (USD)", max_digits=8, decimal_places=2, validators=[MinValueValidator(0)],
    )

    class Meta:
        ordering = ["max_km"]
        verbose_name = "rango de distancia"
        verbose_name_plural = "rangos de distancia"
        constraints = [
            models.CheckConstraint(condition=Q(max_km__gt=0), name="delivery_tier_max_positive"),
            models.CheckConstraint(condition=Q(fee__gte=0), name="delivery_tier_fee_nonnegative"),
        ]

    def __str__(self):
        return f"Menos de {self.max_km} km: ${self.fee}"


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

