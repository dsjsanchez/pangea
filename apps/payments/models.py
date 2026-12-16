import uuid

from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models import Q


class PaymentAttempt(models.Model):
    class Status(models.TextChoices):
        CREATED = "CREATED", "Creado"
        PENDING = "PENDING", "Pendiente"
        SUCCEEDED = "SUCCEEDED", "Exitoso"
        FAILED = "FAILED", "Fallido"
        EXPIRED = "EXPIRED", "Expirado"
        REFUNDED = "REFUNDED", "Devuelto"

    OPEN_STATUSES = (Status.CREATED, Status.PENDING)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="payment_attempts")
    provider = models.CharField(max_length=32)
    reference = models.CharField(max_length=64, unique=True)
    idempotency_key = models.CharField(max_length=64, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="USD")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CREATED, db_index=True)
    checkout_url = models.URLField(max_length=500, blank=True)
    instructions = models.TextField(blank=True, help_text="Instrucciones mostradas al cliente (p. ej. datos bancarios).")
    receipt = models.FileField(
        upload_to="payment_receipts/",
        blank=True,
        validators=[FileExtensionValidator(["pdf", "jpg", "jpeg", "png"])],
        help_text="Comprobante de transferencia subido por el cliente.",
    )
    provider_payload = models.JSONField(default=dict, blank=True, help_text="Metadatos sanitizados; nunca PAN/CVV/secretos.")
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        permissions = [
            ("refund_paymentattempt", "Can refund payment attempts"),
            ("confirm_paymentattempt", "Can confirm or reject bank transfers"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["order"],
                condition=Q(status__in=["CREATED", "PENDING"]),
                name="payment_one_open_attempt_per_order",
            ),
            models.UniqueConstraint(
                fields=["order", "idempotency_key"],
                condition=~Q(idempotency_key=""),
                name="payment_order_idempotency_unique",
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name="payment_amount_positive"),
        ]

    def __str__(self):
        return f"{self.provider}:{self.reference} [{self.status}]"


class PaymentEvent(models.Model):
    provider = models.CharField(max_length=32)
    provider_event_id = models.CharField(max_length=128)
    attempt = models.ForeignKey(PaymentAttempt, null=True, blank=True, on_delete=models.SET_NULL, related_name="events")
    payload = models.JSONField(default=dict, blank=True)
    result = models.CharField(max_length=32, default="PROCESSING")
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["provider", "provider_event_id"], name="paymentevent_provider_event_unique")
        ]
