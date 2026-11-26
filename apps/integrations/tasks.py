import logging
from datetime import datetime, time

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from . import services
from .models import ImportRun, ImportSource

logger = logging.getLogger(__name__)


@shared_task(
    name="integrations.run_source_import",
    autoretry_for=(services.TransientImportError,),
    retry_backoff=60,
    retry_backoff_max=900,
    retry_jitter=True,
    max_retries=3,
)
def run_source_import(source_id: int, trigger: str = ImportRun.Trigger.SCHEDULED) -> int | None:
    source = ImportSource.objects.select_related("store").filter(pk=source_id, enabled=True).first()
    if source is None:
        return None
    if trigger == ImportRun.Trigger.SCHEDULED and not _due(source, timezone.localtime()):
        return None  # otra ejecución ya cubrió el día (despachos duplicados)
    try:
        return services.run_import(source, trigger).pk
    except services.ImportAlreadyRunning:
        logger.info("import already running", extra={"source": source.slug})
        return None


def _due(source: ImportSource, now_local: datetime) -> bool:
    if now_local.time() < source.schedule_time:
        return False
    day_start = datetime.combine(now_local.date(), time.min, tzinfo=now_local.tzinfo)
    runs = ImportRun.objects.filter(source=source, started_at__gte=day_start)
    if runs.filter(status__in=[ImportRun.Status.RUNNING, ImportRun.Status.SUCCEEDED]).exists():
        return False
    return runs.filter(status__in=[ImportRun.Status.FAILED, ImportRun.Status.PARTIAL]).count() < settings.IMPORT_MAX_ATTEMPTS_PER_DAY


@shared_task(name="integrations.dispatch_due_imports")
def dispatch_due_imports() -> int:
    """Corre cada pocos minutos; encola las fuentes cuya hora diaria (America/Guayaquil) ya pasó."""
    now_local = timezone.localtime()
    dispatched = 0
    for source in ImportSource.objects.filter(enabled=True):
        if _due(source, now_local):
            run_source_import.delay(source.pk, ImportRun.Trigger.SCHEDULED)
            dispatched += 1
    return dispatched
