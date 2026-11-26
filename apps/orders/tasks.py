import logging

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail

from . import services
from .models import Order

logger = logging.getLogger(__name__)


@shared_task(name="orders.expire_unpaid_orders")
def expire_unpaid_orders() -> int:
    count = services.expire_unpaid_orders()
    if count:
        logger.info("expired unpaid orders", extra={"count": count})
    return count


@shared_task(name="orders.send_order_notification", autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def send_order_notification(order_id: str, event: str) -> None:
    order = Order.objects.select_related("user").filter(pk=order_id).first()
    if order is None:
        return
    send_mail(
        subject=f"Pedido {str(order.pk)[:8]}: {event}",
        message=f"Su pedido {order.pk} cambió a estado {order.get_status_display()}. Total: {order.total} {order.currency}.",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[order.user.email],
    )
