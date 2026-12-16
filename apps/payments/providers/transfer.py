"""Transferencia bancaria: sin automatización ni webhooks de ningún banco. Un administrador confirma
manualmente, tras verificar el comprobante subido por el cliente, desde Django Admin."""

from django.conf import settings

from .base import EventStatus, PaymentProvider, ProviderPayment, ProviderStatus, ProviderUnavailable


class TransferPaymentProvider(PaymentProvider):
    name = "transfer"
    supports_refund = False  # la devolución de una transferencia se gestiona fuera del sistema (reverso bancario)

    def create_payment(self, attempt) -> ProviderPayment:
        instructions = (
            f"Transfiera {attempt.currency} {attempt.amount} a nombre de {settings.BANK_TRANSFER_HOLDER} "
            f"({settings.BANK_TRANSFER_BANK}, {settings.BANK_TRANSFER_ACCOUNT_TYPE} "
            f"N.º {settings.BANK_TRANSFER_ACCOUNT_NUMBER}, {settings.BANK_TRANSFER_ID_TYPE} "
            f"{settings.BANK_TRANSFER_ID_NUMBER}). Indique como referencia el código {attempt.reference} y suba "
            "el comprobante; un administrador confirmará el pago manualmente."
        )
        return ProviderPayment(external_id=attempt.reference, instructions=instructions)

    def verify_event(self, headers, body: bytes):
        raise ProviderUnavailable(
            "El proveedor 'transfer' no recibe webhooks de ningún banco; la confirmación es manual "
            "(ver apps.payments.services.confirm_transfer)."
        )

    def get_status(self, attempt) -> ProviderStatus:
        return ProviderStatus(EventStatus.PENDING, attempt.amount, attempt.currency, attempt.reference)
