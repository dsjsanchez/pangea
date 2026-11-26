from django.contrib.postgres.indexes import GinIndex, OpClass
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Upper
from django.utils import timezone

from .querysets import OfferQuerySet


class Store(models.Model):
    class Type(models.TextChoices):
        OWN = "OWN", "Propio"
        EXTERNAL = "EXTERNAL", "Externo"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Activo"
        INACTIVE = "INACTIVE", "Inactivo"

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    store_type = models.CharField(max_length=10, choices=Type.choices, default=Type.EXTERNAL)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["store_type"],
                condition=Q(store_type="OWN"),
                name="catalog_store_single_own",
            )
        ]

    @property
    def is_own(self) -> bool:
        return self.store_type == self.Type.OWN

    def __str__(self):
        return self.name


class Category(models.Model):
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=160, unique=True)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name", "id"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Product(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Activo"
        INACTIVE = "INACTIVE", "Inactivo"
        ARCHIVED = "ARCHIVED", "Archivado"

    name = models.CharField(max_length=255)
    brand = models.CharField(max_length=120, blank=True)
    description = models.TextField(blank=True)
    internal_sku = models.CharField(max_length=64, unique=True)
    barcode = models.CharField(max_length=32, blank=True, db_index=True)
    unit = models.CharField(max_length=32, blank=True, help_text="Ej.: unidad, kg, 500 g")
    image = models.ImageField(upload_to="products/", blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.SET_NULL, related_name="products")
    is_provisional = models.BooleanField(
        default=False, help_text="Creado por importación sin correspondencia revisada."
    )
    tax_rate = models.DecimalField(
        max_digits=5,
        decimal_places=4,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="Fracción (0.15 = 15%). Vacío = tasa por defecto configurada.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        indexes = [
            GinIndex(OpClass(Upper("name"), name="gin_trgm_ops"), name="product_name_trgm"),
            GinIndex(OpClass(Upper("brand"), name="gin_trgm_ops"), name="product_brand_trgm"),
            models.Index(fields=["category", "status"]),
            models.Index(fields=["name", "id"], name="product_name_id_idx"),
        ]

    def __str__(self):
        return f"{self.name} ({self.internal_sku})"


class Offer(models.Model):
    class Availability(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Disponible"
        UNAVAILABLE = "UNAVAILABLE", "No disponible"
        UNKNOWN = "UNKNOWN", "Desconocida"

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="offers")
    store = models.ForeignKey(Store, on_delete=models.PROTECT, related_name="offers")
    external_id = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    availability = models.CharField(max_length=12, choices=Availability.choices, default=Availability.UNKNOWN)
    source_url = models.URLField(max_length=500, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(default=timezone.now)

    objects = OfferQuerySet.as_manager()

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["store", "external_id"], name="offer_store_external_id_unique"),
            models.CheckConstraint(condition=Q(price__gte=0), name="offer_price_non_negative"),
        ]
        indexes = [
            models.Index(fields=["product", "store"]),
            models.Index(fields=["store", "last_seen_at"]),
            models.Index(fields=["store", "availability"]),
        ]

    def save(self, *args, **kwargs):
        self.updated_at = timezone.now()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            kwargs["update_fields"] = {*update_fields, "updated_at"}
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.product_id}@{self.store_id}:{self.external_id}"


class PriceHistory(models.Model):
    offer = models.ForeignKey(Offer, on_delete=models.CASCADE, related_name="price_history")
    old_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    new_price = models.DecimalField(max_digits=12, decimal_places=2)
    source = models.CharField(max_length=64)
    changed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-changed_at", "-id"]
        verbose_name_plural = "price history"
        indexes = [models.Index(fields=["offer", "-changed_at"])]
        constraints = [
            models.CheckConstraint(condition=~Q(old_price=F("new_price")), name="pricehistory_price_changed")
        ]
