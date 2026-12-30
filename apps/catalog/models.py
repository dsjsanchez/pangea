from django.conf import settings
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper

from .querysets import OfferQuerySet


class Market(models.Model):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    is_active = models.BooleanField(default=True)
    latitude = models.DecimalField(
        "Latitud", max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.DecimalField(
        "Longitud", max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(latitude__isnull=True, longitude__isnull=True)
                | Q(latitude__isnull=False, longitude__isnull=False),
                name="market_coordinates_both_or_none",
            ),
        ]

    def clean(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValidationError("La latitud y longitud deben indicarse juntas.")

    def __str__(self):
        return self.name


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
    market = models.ForeignKey(Market, on_delete=models.PROTECT, related_name="stores")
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


class PricingSettings(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    global_percentage = models.DecimalField(
        "Porcentaje general", max_digits=7, decimal_places=2, default=0,
        validators=[MinValueValidator(0)],
        help_text="Porcentaje agregado al precio del proveedor para todos los productos. Ejemplo: 10 = 10%.",
    )

    class Meta:
        verbose_name = "configuración general de ganancias"
        verbose_name_plural = "configuración general de ganancias"
        constraints = [
            models.CheckConstraint(condition=Q(id=1), name="pricing_settings_singleton"),
            models.CheckConstraint(condition=Q(global_percentage__gte=0), name="pricing_global_nonnegative"),
        ]

    def __str__(self):
        return "Ganancia general"


class Product(models.Model):
    """Catálogo canónico. El administrador elige una oferta independiente por mercado."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Activo"
        INACTIVE = "INACTIVE", "Inactivo"
        ARCHIVED = "ARCHIVED", "Archivado"

    class MarkupType(models.TextChoices):
        PERCENT = "PERCENT", "Porcentaje"
        FIXED = "FIXED", "Valor fijo por unidad base"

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
    tax_rate = models.DecimalField(
        max_digits=5,
        decimal_places=4,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="Fracción (0.15 = 15%). Vacío = tasa por defecto configurada.",
    )
    markup_type = models.CharField(
        "Tipo de ganancia", max_length=7, choices=MarkupType.choices, default=MarkupType.PERCENT,
    )
    markup_value = models.DecimalField(
        "Ganancia del producto", max_digits=12, decimal_places=2, default=0,
        validators=[MinValueValidator(0)],
        help_text="Porcentaje (10 = 10%) o dólares por unidad base, según el tipo seleccionado.",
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
        constraints = [
            models.CheckConstraint(condition=Q(markup_value__gte=0), name="product_markup_nonnegative"),
            models.CheckConstraint(condition=Q(markup_type__in=["PERCENT", "FIXED"]), name="product_markup_type_valid"),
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


class MarketProductSelection(models.Model):
    """Oferta elegida por el administrador para un producto dentro de un mercado."""

    market = models.ForeignKey(Market, on_delete=models.CASCADE, related_name="product_selections")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="market_selections")
    offer = models.ForeignKey(Offer, on_delete=models.CASCADE, related_name="market_selections")

    class Meta:
        ordering = ["market__name", "product__name"]
        constraints = [
            models.UniqueConstraint(fields=["market", "product"], name="market_product_selection_unique"),
        ]

    def clean(self):
        if self.offer_id and self.product_id and self.offer.product_id != self.product_id:
            raise ValidationError({"offer": "La oferta debe pertenecer al producto seleccionado."})
        if self.market_id and self.offer_id and self.offer.store.market_id != self.market_id:
            raise ValidationError({"offer": "El proveedor de la oferta no está asignado a este mercado."})

    def __str__(self):
        return f"{self.market}: {self.product} · {self.offer.store}"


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
