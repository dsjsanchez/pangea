from django.contrib import admin, messages
from django.utils.html import format_html

from apps.common.admin import ExportCsvMixin
from apps.common.exceptions import DomainError

from . import services
from .models import PaymentAttempt, PaymentEvent


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class PaymentEventInline(admin.TabularInline):
    model = PaymentEvent
    extra = 0
    max_num = 0
    can_delete = False
    fields = ("created_at", "provider_event_id", "result", "processed_at")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(PaymentAttempt)
class PaymentAttemptAdmin(ExportCsvMixin, ReadOnlyAdmin):
    list_display = ("reference", "order", "provider", "amount", "currency", "status", "receipt_link", "created_at")
    list_filter = ("status", "provider")
    search_fields = ("reference", "order__id", "order__user__email")
    date_hierarchy = "created_at"
    list_select_related = ("order",)
    list_per_page = 50
    inlines = [PaymentEventInline]
    actions = ["confirm_transfer", "reject_transfer", "refund", "export_as_csv"]

    @admin.display(description="comprobante")
    def receipt_link(self, obj):
        if not obj.receipt:
            return "-"
        return format_html('<a href="{}" target="_blank">ver</a>', obj.receipt.url)

    def has_confirm_permission(self, request):
        return request.user.has_perm("payments.confirm_paymentattempt")

    def has_refund_permission(self, request):
        return request.user.has_perm("payments.refund_paymentattempt")

    def _confirm(self, request, queryset, accepted: bool, ok_message: str):
        for attempt in queryset:
            try:
                services.confirm_transfer(attempt.pk, request.user, accepted=accepted)
            except DomainError as exc:
                self.message_user(request, f"{attempt.reference}: {exc.message}", level=messages.ERROR)
            else:
                self.message_user(request, f"{attempt.reference}: {ok_message}")

    @admin.action(description="Confirmar transferencia (verificado el comprobante)", permissions=["confirm"])
    def confirm_transfer(self, request, queryset):
        self._confirm(request, queryset.filter(provider="transfer"), True, "confirmada")

    @admin.action(description="Rechazar transferencia", permissions=["confirm"])
    def reject_transfer(self, request, queryset):
        self._confirm(request, queryset.filter(provider="transfer"), False, "rechazada")

    @admin.action(description="Devolver pago (si el proveedor lo soporta)", permissions=["refund"])
    def refund(self, request, queryset):
        for attempt in queryset:
            try:
                services.refund_payment(attempt.pk, request.user)
            except DomainError as exc:
                self.message_user(request, f"{attempt.reference}: {exc.message}", level=messages.ERROR)


@admin.register(PaymentEvent)
class PaymentEventAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "provider", "provider_event_id", "result", "attempt")
    list_filter = ("provider", "result")
    search_fields = ("provider_event_id", "attempt__reference")
    date_hierarchy = "created_at"
    list_per_page = 50
