from django.contrib import admin, messages

from apps.common.admin import ExportCsvMixin
from apps.common.exceptions import DomainError

from . import services
from .models import Delivery, DeliveryDistanceTier, DeliveryEvent, DeliveryPricing, DeliveryZone


@admin.register(DeliveryPricing)
class DeliveryPricingAdmin(admin.ModelAdmin):
    list_display = ("__str__", "method", "price_per_km", "truck_surcharge")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DeliveryDistanceTier)
class DeliveryDistanceTierAdmin(admin.ModelAdmin):
    list_display = ("max_km", "fee")
    ordering = ("max_km",)


@admin.register(DeliveryZone)
class DeliveryZoneAdmin(ExportCsvMixin, admin.ModelAdmin):
    list_display = ("name", "city", "fee", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "city")


class DeliveryEventInline(admin.TabularInline):
    model = DeliveryEvent
    extra = 0
    fields = ("created_at", "kind", "status", "note", "actor")
    readonly_fields = ("created_at", "kind", "status", "actor")

    def has_change_permission(self, request, obj=None):
        return False  # historial inmutable; solo se agregan incidencias

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Delivery)
class DeliveryAdmin(ExportCsvMixin, admin.ModelAdmin):
    list_display = ("id", "order", "status", "courier", "fee", "assigned_at", "delivered_at")
    list_filter = ("status",)
    search_fields = ("order__id", "order__user__email", "courier__email")
    list_select_related = ("order", "courier")
    list_per_page = 50
    fields = ("order", "status", "courier", "fee", "assigned_at", "picked_up_at", "delivered_at")
    readonly_fields = ("order", "status", "fee", "assigned_at", "picked_up_at", "delivered_at")
    inlines = [DeliveryEventInline]
    actions = ["mark_picked_up", "mark_delivered", "mark_failed", "mark_cancelled", "export_as_csv"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "courier":
            kwargs["queryset"] = services.couriers()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        # La asignación pasa por el servicio (validaciones, historial y auditoría).
        if "courier" in form.changed_data and obj.courier_id:
            try:
                services.assign_courier(obj.pk, obj.courier, request.user)
            except DomainError as exc:
                self.message_user(request, exc.message, level=messages.ERROR)

    def save_formset(self, request, form, formset, change):
        if formset.model is DeliveryEvent:
            for f in formset.forms:
                note = f.cleaned_data.get("note") if f.has_changed() else None
                if note and f.instance.pk is None:
                    services.add_incident(form.instance.pk, note, request.user)
            return
        super().save_formset(request, form, formset, change)

    def _transition(self, request, queryset, status):
        for delivery in queryset:
            try:
                services.transition_delivery(delivery.pk, status, request.user, "admin action")
            except DomainError as exc:
                self.message_user(request, f"{delivery.pk}: {exc.message}", level=messages.ERROR)

    @admin.action(description="Marcar como recogida", permissions=["change"])
    def mark_picked_up(self, request, queryset):
        self._transition(request, queryset, Delivery.Status.PICKED_UP)

    @admin.action(description="Marcar como entregada", permissions=["change"])
    def mark_delivered(self, request, queryset):
        self._transition(request, queryset, Delivery.Status.DELIVERED)

    @admin.action(description="Marcar como fallida", permissions=["change"])
    def mark_failed(self, request, queryset):
        self._transition(request, queryset, Delivery.Status.FAILED)

    @admin.action(description="Cancelar entrega", permissions=["change"])
    def mark_cancelled(self, request, queryset):
        self._transition(request, queryset, Delivery.Status.CANCELLED)
