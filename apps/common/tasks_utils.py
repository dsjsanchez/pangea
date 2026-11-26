import logging

from django.db import transaction

logger = logging.getLogger(__name__)


def enqueue_on_commit(task, *args, **kwargs) -> None:
    """Encola tras el commit. Un fallo del broker no debe romper la operación de negocio:
    las tareas críticas tienen reconciliación periódica (beat)."""

    def _send():
        try:
            task.delay(*args, **kwargs)
        except Exception:
            logger.exception("could not enqueue task", extra={"task_name": getattr(task, "name", str(task))})

    transaction.on_commit(_send)
