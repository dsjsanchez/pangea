from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.template.response import TemplateResponse
from django.urls import path, reverse

from . import csv_import
from .models import Category, Offer, PriceHistory, Product, Store
from .services import log_price_change


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "store_type", "status")
    list_filter = ("store_type", "status")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "parent", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "slug")
    autocomplete_fields = ("parent",)
    prepopulated_fields = {"slug": ("name",)}
    list_per_page = 50


class CsvUploadForm(forms.Form):
    file = forms.FileField(label="Archivo CSV")

    def clean_file(self):
        f = self.cleaned_data["file"]
        csv_import.validate_upload(f)
        return f


class OfferInline(admin.TabularInline):
    model = Offer
    extra = 0
    fields = ("store", "external_id", "price", "availability", "last_seen_at")
    readonly_fields = ("store", "external_id", "price", "availability", "last_seen_at")
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "brand", "internal_sku", "category", "status", "is_provisional", "updated_at")
    list_filter = ("status", "is_provisional", "category")
    search_fields = ("name", "brand", "internal_sku", "barcode")
    autocomplete_fields = ("category",)
    list_per_page = 50
    list_select_related = ("category",)
    inlines = [OfferInline]
    change_list_template = "admin/catalog/product/change_list.html"

    def get_readonly_fields(self, request, obj=None):
        return ("internal_sku", "created_at", "updated_at") if obj else ("created_at", "updated_at")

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
                report = csv_import.import_own_products(form.cleaned_data["file"].read(), actor=request.user)
                if report.ok:
                    messages.success(request, f"Importadas {report.rows} filas ({report.created} nuevas).")
        else:
            form = CsvUploadForm()
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Importar productos propios (CSV)",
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


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    list_display = ("id", "product", "store", "external_id", "price", "availability", "last_seen_at")
    list_filter = ("store", "availability")
    search_fields = ("product__name", "product__internal_sku", "external_id")
    autocomplete_fields = ("product",)
    list_select_related = ("product", "store")
    list_per_page = 50
    inlines = [PriceHistoryInline]
    readonly_fields = ("updated_at",)

    def get_readonly_fields(self, request, obj=None):
        base = list(super().get_readonly_fields(request, obj))
        if obj is None:
            return base
        base += ["store", "external_id"]
        if not obj.store.is_own:
            # Datos de fuentes externas: solo la importación los modifica; el operador puede reasignar el producto.
            base += ["price", "availability", "source_url", "last_seen_at"]
        return base

    def save_model(self, request, obj, form, change):
        old_price = Offer.objects.filter(pk=obj.pk).values_list("price", flat=True).first() if change else None
        super().save_model(request, obj, form, change)
        if change and old_price is not None and old_price != obj.price:
            log_price_change(obj, old_price, obj.price, "admin", request.user)

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) and (obj is None or obj.store.is_own)


@admin.register(PriceHistory)
class PriceHistoryAdmin(admin.ModelAdmin):
    list_display = ("offer", "old_price", "new_price", "source", "changed_at")
    list_filter = ("source",)
    search_fields = ("offer__external_id", "offer__product__name")
    date_hierarchy = "changed_at"
    list_per_page = 50

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
