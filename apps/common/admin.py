import csv

from django.contrib import admin
from django.http import HttpResponse

from .models import AuditLog


class ExportCsvMixin:
    """Agrega una acción "Descargar CSV de la selección" a cualquier ModelAdmin.

    Exporta las columnas de ``list_display`` (resolviendo *callables*/propiedades del admin
    igual que lo hace la lista de cambios), para que lo que se ve en pantalla sea lo que se descarga.
    """

    actions = ["export_as_csv"]

    @admin.action(description="Descargar CSV de la selección")
    def export_as_csv(self, request, queryset):
        field_names = [f for f in self.list_display if f != "action_checkbox"]
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f"attachment; filename={self.model._meta.model_name}.csv"
        writer = csv.writer(response)
        writer.writerow(field_names)
        for obj in queryset:
            row = []
            for field in field_names:
                if hasattr(self, field):
                    value = getattr(self, field)(obj)
                else:
                    value = getattr(obj, field, "")
                row.append("" if value is None else str(value))
            writer.writerow(row)
        return response


@admin.register(AuditLog)
class AuditLogAdmin(ExportCsvMixin, admin.ModelAdmin):
    list_display = ("created_at", "action", "entity_type", "entity_id", "actor")
    list_filter = ("action", "entity_type")
    search_fields = ("entity_id", "action", "actor__email")
    date_hierarchy = "created_at"
    list_per_page = 50
    list_select_related = ("actor",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
