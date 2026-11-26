from celery import shared_task

from . import services


@shared_task(name="payments.reconcile_pending_payments")
def reconcile_pending_payments() -> int:
    return services.reconcile_pending_payments()
