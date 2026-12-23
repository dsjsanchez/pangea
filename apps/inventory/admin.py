from django import forms
from django.contrib import admin

from apps.common.admin import ExportCsvMixin
from apps.common.exceptions import DomainError

from .models import Inventory, StockMovement
from .services import adjust_stock


class InventoryForm(forms.ModelForm):
    adjustment = forms.IntegerField(
        required=False, initial=0, help_text="Delta con signo (+10 / -3). El stock solo cambia por esta vía."
    )
    reason = forms.CharField(required=False, max_length=255)

    class Meta:
        model = Inventory
        fields = ["offer"]

    def clean(self):
        data = super().clean()
        if self.instance.pk is None and data.get("adjustment", 0) < 0:
            raise forms.ValidationError("El ajuste inicial no puede ser negativo.")
        return data


class StockMovementInline(admin.TabularInline):
    model = StockMovement
    extra = 0
    max_num = 0
    can_delete = False
    fields = ("created_at", "movement_type", "quantity", "stock_after", "reserved_after", "order", "actor", "reason")
    readonly_fields = fields
    ordering = ("-created_at",)

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Inventory)
class InventoryAdmin(ExportCsvMixin, admin.ModelAdmin):
    form = InventoryForm
    list_display = ("offer", "stock_on_hand", "reserved", "available", "updated_at")
    search_fields = ("offer__product__name", "offer__product__internal_sku")
    autocomplete_fields = ("offer",)
    list_select_related = ("offer__product",)
    list_per_page = 50
    inlines = [StockMovementInline]
    actions = ["export_as_csv"]

    def get_fields(self, request, obj=None):
        return ["offer", "stock_on_hand", "reserved", "adjustment", "reason"] if obj else ["offer", "adjustment", "reason"]

    def get_readonly_fields(self, request, obj=None):
        return ("offer", "stock_on_hand", "reserved") if obj else ()

    @admin.display(description="available")
    def available(self, obj):
        return obj.available

    def save_model(self, request, obj, form, change):
        if not change:
            obj.save()
        delta = form.cleaned_data.get("adjustment") or 0
        if delta:
            try:
                adjust_stock(obj, delta, actor=request.user, reason=form.cleaned_data.get("reason", ""))
            except DomainError as exc:
                self.message_user(request, exc.message, level="error")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StockMovement)
class StockMovementAdmin(ExportCsvMixin, admin.ModelAdmin):
    list_display = ("created_at", "inventory", "movement_type", "quantity", "order", "actor")
    list_filter = ("movement_type",)
    search_fields = ("inventory__offer__product__name", "order__id")
    list_per_page = 50

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
