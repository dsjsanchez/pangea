from django.contrib import admin

from apps.common.admin import ExportCsvMixin

from .models import Cart, CartItem


class CartItemInline(admin.TabularInline):
    model = CartItem
    extra = 0
    can_delete = False
    readonly_fields = ("offer", "quantity")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Cart)
class CartAdmin(ExportCsvMixin, admin.ModelAdmin):
    list_display = ("id", "user", "market", "is_active", "updated_at")
    list_filter = ("market", "is_active")
    search_fields = ("user__email",)
    list_select_related = ("user", "market")
    list_per_page = 50
    inlines = [CartItemInline]
    actions = ["export_as_csv"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
