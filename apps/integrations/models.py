import datetime

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class ImportSource(models.Model):
    class Adapter(models.TextChoices):
        FIXTURE = "fixture", "Fixture reproducible (simulado)"
        SYNTHETIC = "synthetic", "Datos sintéticos (simulado)"

    store = models.ForeignKey("catalog.Store", on_delete=models.PROTECT, related_name="import_sources")
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=120, unique=True)
    adapter = models.CharField(max_length=32, choices=Adapter.choices)
    config = models.JSONField(default=dict, blank=True, help_text="Parámetros del adaptador. Sin secretos en claro.")
    enabled = models.BooleanField(default=False, help_text="Las fuentes reales requieren autorización documentada.")
    schedule_time = models.TimeField(
        default=datetime.time(3, 0), help_text="Hora diaria America/Guayaquil."
    )
    batch_size = models.PositiveIntegerField(default=500)
    max_absent_ratio = models.DecimalField(
        max_digits=4, decimal_places=3, default="0.200",
        help_text="Si una corrida completa marcaría más de esta fracción de ofertas como ausentes, no se marca ninguna y se alerta.",
    )
    max_drop_ratio = models.DecimalField(
        max_digits=4, decimal_places=3, default="0.300",
        help_text="Caída máxima de registros vs. la última corrida completa antes de considerarla anómala.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def clean(self):
        if self.store_id and self.store.store_type != "EXTERNAL":
            raise ValidationError("Una fuente de importación solo puede alimentar una tienda EXTERNAL.")

    def __str__(self):
        return self.name


class ImportRun(models.Model):
    class Status(models.TextChoices):
        RUNNING = "RUNNING", "En curso"
        SUCCEEDED = "SUCCEEDED", "Exitosa"
        PARTIAL = "PARTIAL", "Parcial/anómala"
        FAILED = "FAILED", "Fallida"

    class Trigger(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Programada"
        MANUAL = "MANUAL", "Manual"

    source = models.ForeignKey(ImportSource, on_delete=models.CASCADE, related_name="runs")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RUNNING, db_index=True)
    trigger = models.CharField(max_length=10, choices=Trigger.choices, default=Trigger.MANUAL)
    is_complete = models.BooleanField(default=False)
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)
    heartbeat_at = models.DateTimeField()
    found = models.PositiveIntegerField(default=0)
    valid = models.PositiveIntegerField(default=0)
    created = models.PositiveIntegerField(default=0)
    updated = models.PositiveIntegerField(default=0)
    unchanged = models.PositiveIntegerField(default=0)
    rejected = models.PositiveIntegerField(default=0)
    absent_marked = models.PositiveIntegerField(default=0)
    duration_seconds = models.FloatField(null=True, blank=True)
    error_summary = models.CharField(max_length=500, blank=True)
    rejected_samples = models.JSONField(default=list, blank=True)
    alerts = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-started_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["source"], condition=Q(status="RUNNING"), name="importrun_one_running_per_source"
            )
        ]
        indexes = [models.Index(fields=["source", "-started_at"])]

    def __str__(self):
        return f"{self.source.slug} #{self.pk} {self.status}"
