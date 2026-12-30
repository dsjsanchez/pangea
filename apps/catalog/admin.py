from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.template.response import TemplateResponse
from django.urls import path, reverse

from apps.common.admin import ExportCsvMixin
from apps.common.audit import record_audit

from . import csv_import
from .models import (
    Category,
    Market,
    MarketProductSelection,
    Offer,
    OfferUnitPrice,
    PriceHistory,
    PricingSettings,
    Product,
    ProductUnit,
    SaleUnit,
    Store,
)
from .services import log_price_change


@admin.register(PricingSettings)
class PricingSettingsAdmin(admin.ModelAdmin):
    list_display = ("__str__", "global_percentage")
    fields = ("global_percentage",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Store)
class StoreAdmin(ExportCsvMixin, admin.ModelAdmin):
    list_display = ("name", "slug", "owner", "market", "status")
    list_filter = ("status", "market")
    search_fields = ("name", "slug", "owner__email")
    autocomplete_fields = ("owner",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Market)
class MarketAdmin(ExportCsvMixin, admin.ModelAdmin):
    list_display = ("name", "slug", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Category)
class CategoryAdmin(ExportCsvMixin, admin.ModelAdmin):
    list_display = ("name", "slug", "parent", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "slug")
    autocomplete_fields = ("parent",)
    prepopulated_fields = {"slug": ("name",)}
    list_per_page = 50


@admin.register(SaleUnit)
class SaleUnitAdmin(ExportCsvMixin, admin.ModelAdmin):
    """Catálogo global de unidades de venta. Solo el administrador las crea/edita;
    los proveedores solo pueden elegir entre las que ya existen aquí."""

    list_display = ("name", "slug", "factor", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
    list_per_page = 50


class CsvUploadForm(forms.Form):
    store = forms.ModelChoiceField(queryset=Store.objects.all(), label="Proveedor")
    file = forms.FileField(label="Archivo CSV")

    def clean_file(self):
        f = self.cleaned_data["file"]
        csv_import.validate_upload(f)
        return f


class ProductUnitInline(admin.TabularInline):
    """Qué unidades de venta puede usar este producto. Lo decide el administrador;
    cada proveedor fija luego su propio precio para cada una (ver Offer)."""

    model = ProductUnit
    extra = 0
    fields = ("sale_unit", "is_active")
    autocomplete_fields = ("sale_unit",)


class OfferInline(admin.TabularInline):
    """Ofertas de distintos proveedores para este producto; aquí el administrador compara precios."""

    model = Offer
    fk_name = "product"
    extra = 0
    fields = ("store", "supplier_sku", "cheapest_price_display", "is_active", "stock_display")
    readonly_fields = ("store", "supplier_sku", "cheapest_price_display", "is_active", "stock_display")
    can_delete = False
    show_change_link = True

    @admin.display(description="desde")
    def cheapest_price_display(self, obj):
        cheapest = obj.cheapest_unit_price
        return f"{cheapest.price} ({cheapest.product_unit.sale_unit.name})" if cheapest else "-"

    @admin.display(description="stock")
    def stock_display(self, obj):
        inv = getattr(obj, "inventory", None)
        return inv.available if inv else "-"

    def has_add_permission(self, request, obj=None):
        return False


class MarketProductSelectionInline(admin.TabularInline):
    model = MarketProductSelection
    extra = 0
    autocomplete_fields = ("market", "offer")


@admin.register(Product)
class ProductAdmin(ExportCsvMixin, admin.ModelAdmin):
    list_display = ("name", "brand", "internal_sku", "category", "status", "is_provisional", "updated_at")
    list_filter = ("status", "is_provisional", "category")
    search_fields = ("name", "brand", "internal_sku", "barcode")
    autocomplete_fields = ("category",)
    list_per_page = 50
    list_select_related = ("category",)
    inlines = [ProductUnitInline, OfferInline, MarketProductSelectionInline]
    change_list_template = "admin/catalog/product/change_list.html"
    fields = (
        "name", "brand", "description", "internal_sku", "barcode", "image",
        "status", "category", "tax_rate", "markup_type", "markup_value", "is_provisional",
    )

    def get_readonly_fields(self, request, obj=None):
        return ("internal_sku", "is_provisional") if obj else ()

    def save_formset(self, request, form, formset, change):
        super().save_formset(request, form, formset, change)
        if formset.model is MarketProductSelection:
            product = form.instance
            product.is_provisional = not product.market_selections.exists()
            product.save(update_fields=["is_provisional", "updated_at"])
            for selection in [*formset.new_objects, *(obj for obj, _ in formset.changed_objects)]:
                record_audit(
                    request.user,
                    "product.market_offer_selected",
                    product,
                    {"market_id": selection.market_id, "offer_id": selection.offer_id},
                )

    def get_urls(self):
        custom = [path("import-csv/", self.admin_site.admin_view(self.import_csv), name="catalog_product_import_csv")]
        return custom + super().get_urls()

    def import_csv(self, request):
        if not (self.has_add_permission(request) and self.has_change_permission(request)):
            raise PermissionDenied
        report = None
        if request.method == "POST":
            form = CsvUploadForm(request.POST, request.FILES)
            if form.is_valid():
                report = csv_import.import_supplier_products(
                    form.cleaned_data["file"].read(), form.cleaned_data["store"], actor=request.user
                )
                if report.ok:
                    messages.success(request, f"Importadas {report.rows} filas ({report.created} nuevas).")
        else:
            form = CsvUploadForm()
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Importar productos de un proveedor (CSV)",
            "form": form,
            "report": report,
            "columns": ", ".join(csv_import.REQUIRED + csv_import.OPTIONAL),
            "changelist_url": reverse("admin:catalog_product_changelist"),
        }
        return TemplateResponse(request, "admin/catalog/import_csv.html", context)


class PriceHistoryInline(admin.TabularInline):
    model = PriceHistory
    extra = 0
    can_delete = False
    readonly_fields = ("old_price", "new_price", "source", "changed_at")
    max_num = 0

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(ProductUnit)
class ProductUnitAdmin(ExportCsvMixin, admin.ModelAdmin):
    """Registrado solo para que funcione el autocompletado en OfferUnitPriceAdmin;
    gestionar las unidades de un producto normalmente desde la página del Product."""

    list_display = ("product", "sale_unit", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("product__name", "sale_unit__name")
    autocomplete_fields = ("product", "sale_unit")
    list_per_page = 50


class OfferUnitPriceInline(admin.TabularInline):
    """Solo lectura: el precio de cada unidad se edita en su propia página (registra historial ahí)."""

    model = OfferUnitPrice
    extra = 0
    fields = ("product_unit", "price", "is_active", "updated_at")
    readonly_fields = fields
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Offer)
class OfferAdmin(ExportCsvMixin, admin.ModelAdmin):
    """Reasignar 'product' permite fusionar un producto duplicado (creado por un proveedor)
    con el producto canónico ya existente de otro proveedor."""

    list_display = ("id", "product", "store", "supplier_sku", "is_active", "stock_display", "updated_at")
    list_filter = ("store", "is_active")
    search_fields = ("product__name", "product__internal_sku", "supplier_sku")
    autocomplete_fields = ("product", "store")
    list_select_related = ("product", "store")
    list_per_page = 50
    inlines = [OfferUnitPriceInline]
    readonly_fields = ("updated_at", "created_at")

    @admin.display(description="stock")
    def stock_display(self, obj):
        inv = getattr(obj, "inventory", None)
        return inv.available if inv else "-"


@admin.register(OfferUnitPrice)
class OfferUnitPriceAdmin(ExportCsvMixin, admin.ModelAdmin):
    """El precio que un proveedor fija para una unidad de venta de su oferta. Editar aquí
    registra el cambio en el historial de precios (ver abajo)."""

    list_display = ("offer", "product_unit", "price", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("offer__product__name", "offer__store__name", "product_unit__sale_unit__name")
    autocomplete_fields = ("offer", "product_unit")
    list_select_related = ("offer__product", "offer__store", "product_unit__sale_unit")
    list_per_page = 50
    inlines = [PriceHistoryInline]

    def save_model(self, request, obj, form, change):
        old_price = OfferUnitPrice.objects.filter(pk=obj.pk).values_list("price", flat=True).first() if change else None
        super().save_model(request, obj, form, change)
        if change and old_price is not None and old_price != obj.price:
            log_price_change(obj, old_price, obj.price, "admin", request.user)


@admin.register(PriceHistory)
class PriceHistoryAdmin(ExportCsvMixin, admin.ModelAdmin):
    list_display = ("offer_unit_price", "old_price", "new_price", "source", "changed_at")
    list_filter = ("source",)
    search_fields = ("offer_unit_price__offer__supplier_sku", "offer_unit_price__offer__product__name")
    date_hierarchy = "changed_at"
    list_per_page = 50

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
