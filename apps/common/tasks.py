import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


@shared_task(name="common.purge_expired_records")
def purge_expired_records() -> dict:
    """Retención configurable. Nunca borra pedidos, pagos ni stock; solo registros operativos."""
    from apps.common.models import AuditLog
    from apps.integrations.models import ImportRun
    from apps.orders.models import Quote
    from apps.payments.models import PaymentEvent

    now = timezone.now()
    result = {
        "audit_logs": AuditLog.objects.filter(
            created_at__lt=now - timedelta(days=settings.RETENTION_AUDIT_LOG_DAYS)
        ).delete()[0],
        "import_runs": ImportRun.objects.exclude(status=ImportRun.Status.RUNNING)
        .filter(started_at__lt=now - timedelta(days=settings.RETENTION_IMPORT_RUN_DAYS))
        .delete()[0],
        "payment_events": PaymentEvent.objects.filter(
            created_at__lt=now - timedelta(days=settings.RETENTION_PAYMENT_EVENT_DAYS)
        ).delete()[0],
        "quotes": Quote.objects.filter(
            created_at__lt=now - timedelta(days=settings.RETENTION_QUOTE_DAYS), order__isnull=True
        ).delete()[0],
    }
    logger.info("retention purge", extra=result)
    return result
