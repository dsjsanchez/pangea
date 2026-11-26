from django.core.management.base import BaseCommand, CommandError

from apps.common.exceptions import DomainError
from apps.payments import services
from apps.payments.models import PaymentAttempt
from apps.payments.providers.fake import build_event


class Command(BaseCommand):
    help = "Simula un webhook firmado del proveedor FAKE para una referencia de pago (solo desarrollo)."

    def add_arguments(self, parser):
        parser.add_argument("reference")
        parser.add_argument("--status", choices=["succeeded", "failed", "pending"], default="succeeded")
        parser.add_argument("--event-id", default=None, help="Reutilícelo para probar idempotencia.")

    def handle(self, *args, **opts):
        attempt = PaymentAttempt.objects.filter(provider="fake", reference=opts["reference"]).first()
        if attempt is None:
            raise CommandError("Referencia inexistente para el proveedor fake.")
        status = opts["status"].upper()
        PaymentAttempt.objects.filter(pk=attempt.pk).update(
            provider_payload={**attempt.provider_payload, "simulated_status": status}
        )
        body, headers = build_event(attempt.reference, status, attempt.amount, attempt.currency, opts["event_id"])
        try:
            result = services.handle_webhook("fake", headers, body)
        except DomainError as exc:
            raise CommandError(exc.message)
        self.stdout.write(f"resultado: {result}")
