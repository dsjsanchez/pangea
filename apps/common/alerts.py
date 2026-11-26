import logging

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger("alerts")


def send_alert(subject: str, body: str = "", **context) -> None:
    """Alerta operativa: log de nivel ERROR (para el agregador de logs) y correo si hay destinatarios."""
    logger.error("ALERT %s", subject, extra={"alert": True, **context})
    if settings.ALERT_EMAIL_RECIPIENTS:
        try:
            send_mail(
                f"[ALERT] {subject}",
                body or subject,
                settings.DEFAULT_FROM_EMAIL,
                settings.ALERT_EMAIL_RECIPIENTS,
                fail_silently=True,
            )
        except Exception:
            logger.exception("alert email failed")
