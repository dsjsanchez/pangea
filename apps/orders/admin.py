from django.contrib import admin, messages

from apps.common.exceptions import DomainError

from . import services
from .models import Order, OrderItem, OrderStatusHistory, Quote


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    max_num = 0
    can_delete = False
    fields = ("product_name", "product_sku", "store_name", "quantity", "unit_price", "tax_amount", "line_total")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


class HistoryInline(admin.TabularInline):
    model = OrderStatusHistory
    extra = 0
    max_num = 0
    can_delete = False
    fields = ("created_at", "from_status", "to_status", "actor", "reason")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "status", "total", "currency", "external_confirmation", "refund_status", "created_at")
    list_filter = ("status", "external_confirmation", "refund_status", "has_external_items")
    search_fields = ("id", "user__email", "shipping_city")
    date_hierarchy = "created_at"
    list_select_related = ("user",)
    list_per_page = 50
    inlines = [OrderItemInline, HistoryInline]
    actions = ["cancel_orders", "confirm_external", "reject_external", "accept_review", "reject_review"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]  # todo es de solo lectura; los cambios van por acciones

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def _run(self, request, queryset, func, ok_message):
        done = 0
        for order in queryset:
            try:
                func(order)
                done += 1
            except DomainError as exc:
                self.message_user(request, f"{order.pk}: {exc.message}", level=messages.ERROR)
        if done:
            self.message_user(request, f"{ok_message}: {done}")

    @admin.action(description="Cancelar pedidos (compensa inventario; devolución pendiente si ya se pagó)", permissions=["change"])
    def cancel_orders(self, request, queryset):
        self._run(
            request, queryset,
            lambda o: services.cancel_order(o.pk, request.user, "cancelled by operator (admin)"),
            "Cancelados",
        )

    @admin.action(description="Confirmar productos externos", permissions=["change"])
    def confirm_external(self, request, queryset):
        self._run(request, queryset, lambda o: services.confirm_external_items(o.pk, request.user, True), "Confirmados")

    @admin.action(description="Rechazar productos externos (cancela)", permissions=["change"])
    def reject_external(self, request, queryset):
        self._run(request, queryset, lambda o: services.confirm_external_items(o.pk, request.user, False), "Rechazados")

    @admin.action(description="Revisión de pago: aceptar", permissions=["change"])
    def accept_review(self, request, queryset):
        self._run(request, queryset, lambda o: services.resolve_payment_review(o.pk, request.user, True), "Aceptados")

    @admin.action(description="Revisión de pago: rechazar (cancela)", permissions=["change"])
    def reject_review(self, request, queryset):
        self._run(request, queryset, lambda o: services.resolve_payment_review(o.pk, request.user, False), "Rechazados")


@admin.register(Quote)
class QuoteAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "total", "expires_at", "consumed_at")
    search_fields = ("id", "user__email")
    list_select_related = ("user",)

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
