from django.conf import settings
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper

from .querysets import OfferQuerySet


class Store(models.Model):
    """Perfil de un proveedor: cada proveedor (usuario) tiene exactamente una tienda."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Activo"
        INACTIVE = "INACTIVE", "Inactivo"

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="store",
        help_text="Usuario proveedor dueño de esta tienda.",
    )
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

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
    """Catálogo canónico. Varios proveedores pueden ofertar el mismo producto (ver Offer);
    `selected_offer` es la oferta que el administrador decidió mostrar al cliente."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Activo"
        INACTIVE = "INACTIVE", "Inactivo"
        ARCHIVED = "ARCHIVED", "Archivado"

    name = models.CharField(max_length=255)
    brand = models.CharField(max_length=120, blank=True)
    description = models.TextField(blank=True)
    internal_sku = models.CharField(max_length=64, unique=True)
    barcode = models.CharField(max_length=32, blank=True, db_index=True)
    image = models.ImageField(upload_to="products/", blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.SET_NULL, related_name="products")
    is_provisional = models.BooleanField(
        default=True, help_text="Creado por un proveedor; pendiente de revisión del administrador."
    )
    selected_offer = models.ForeignKey(
        "Offer", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="Oferta (proveedor + precio) que ve el cliente para este producto. La elige el administrador.",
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
    """La oferta de UN proveedor sobre UN producto: su inventario y, por cada unidad de venta
    habilitada para el producto (ver ProductUnit), su propio precio (ver OfferUnitPrice)."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="offers")
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="offers")
    supplier_sku = models.CharField(max_length=100, blank=True, help_text="Código interno del proveedor (informativo).")
    is_active = models.BooleanField(default=True, help_text="El proveedor puede pausar su oferta sin borrarla.")
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = OfferQuerySet.as_manager()

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["store", "product"], name="offer_store_product_unique"),
        ]
        indexes = [
            models.Index(fields=["product", "store"]),
            models.Index(fields=["store", "is_active"]),
        ]

    def __str__(self):
        return f"{self.product_id}@{self.store_id}"

    @property
    def cheapest_unit_price(self):
        """La unidad activa más barata de esta oferta, o None si no tiene ninguna fijada."""
        return (
            self.unit_prices.filter(is_active=True, product_unit__is_active=True)
            .select_related("product_unit__sale_unit")
            .order_by("price")
            .first()
        )


class SaleUnit(models.Model):
    """Catálogo global de unidades de venta (p. ej. 'Quintal (100 lb)', 'Caja (12 u)').
    Solo el administrador las crea/edita desde Django Admin; los proveedores eligen entre
    las que el administrador ya asignó a cada producto (ver ProductUnit)."""

    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=60, unique=True)
    factor = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        help_text="Equivalencia en unidades base de inventario (ej.: si la base es 'libra', Quintal = 100).",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ProductUnit(models.Model):
    """Qué unidades de venta están habilitadas para un producto. Las asigna el administrador;
    cada proveedor fija su propio precio para cada una (ver OfferUnitPrice)."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="product_units")
    sale_unit = models.ForeignKey(SaleUnit, on_delete=models.PROTECT, related_name="product_units")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sale_unit__name"]
        constraints = [models.UniqueConstraint(fields=["product", "sale_unit"], name="product_unit_unique")]

    def __str__(self):
        return f"{self.product} · {self.sale_unit}"


class OfferUnitPrice(models.Model):
    """El precio que UN proveedor fija para UNA de las unidades de venta habilitadas de su oferta."""

    offer = models.ForeignKey(Offer, on_delete=models.CASCADE, related_name="unit_prices")
    product_unit = models.ForeignKey(ProductUnit, on_delete=models.PROTECT, related_name="offer_prices")
    price = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    is_active = models.BooleanField(default=True, help_text="El proveedor puede pausar el precio de esta unidad.")
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["product_unit__sale_unit__name"]
        constraints = [
            models.UniqueConstraint(fields=["offer", "product_unit"], name="offer_unit_price_unique"),
            models.CheckConstraint(condition=Q(price__gte=0), name="offer_unit_price_non_negative"),
        ]

    def __str__(self):
        return f"{self.offer} · {self.product_unit.sale_unit.name} = {self.price}"


class PriceHistory(models.Model):
    offer_unit_price = models.ForeignKey(OfferUnitPrice, on_delete=models.CASCADE, related_name="price_history")
    old_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    new_price = models.DecimalField(max_digits=12, decimal_places=2)
    source = models.CharField(max_length=64)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-changed_at", "-id"]
        verbose_name_plural = "price history"
        indexes = [models.Index(fields=["offer_unit_price", "-changed_at"])]
