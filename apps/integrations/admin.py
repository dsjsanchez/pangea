from django.contrib import admin, messages

from apps.common.tasks_utils import enqueue_on_commit

from .models import ImportRun, ImportSource
from .tasks import run_source_import


@admin.register(ImportSource)
class ImportSourceAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "store", "adapter", "enabled", "schedule_time")
    list_filter = ("enabled", "adapter", "store")
    search_fields = ("name", "slug")
    autocomplete_fields = ("store",)
    actions = ["run_now"]

    @admin.action(description="Ejecutar importación ahora (Celery)", permissions=["run"])
    def run_now(self, request, queryset):
        for source in queryset.filter(enabled=True):
            enqueue_on_commit(run_source_import, source.pk, ImportRun.Trigger.MANUAL)
        self.message_user(request, "Importaciones encoladas (solo fuentes habilitadas).", level=messages.INFO)

    def has_run_permission(self, request):
        return request.user.has_perm("integrations.add_importrun")


@admin.register(ImportRun)
class ImportRunAdmin(admin.ModelAdmin):
    list_display = (
        "id", "source", "status", "trigger", "is_complete", "started_at", "duration_seconds",
        "found", "created", "updated", "unchanged", "rejected", "absent_marked",
    )
    list_filter = ("status", "trigger", "is_complete", "source")
    date_hierarchy = "started_at"
    list_per_page = 50
    list_select_related = ("source",)

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
