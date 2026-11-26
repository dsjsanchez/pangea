from django.contrib import admin, messages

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
class PaymentAttemptAdmin(ReadOnlyAdmin):
    list_display = ("reference", "order", "provider", "amount", "currency", "status", "created_at")
    list_filter = ("status", "provider")
    search_fields = ("reference", "order__id", "order__user__email")
    date_hierarchy = "created_at"
    list_select_related = ("order",)
    list_per_page = 50
    inlines = [PaymentEventInline]
    actions = ["refund"]

    def has_refund_permission(self, request):
        return request.user.has_perm("payments.refund_paymentattempt")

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
