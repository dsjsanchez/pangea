from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal


class InvalidWebhook(Exception):
    """Firma ausente/incorrecta o cuerpo ilegible."""


class ProviderUnavailable(Exception):
    """Proveedor no configurado, deshabilitado o que no admite esta operación."""


class RefundNotSupported(Exception):
    pass


class EventStatus:
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    PENDING = "PENDING"


@dataclass
class ProviderPayment:
    external_id: str
    checkout_url: str = ""
    instructions: str = ""
    status: str = EventStatus.PENDING
    raw: dict = field(default_factory=dict)


@dataclass
class ProviderEvent:
    event_id: str
    reference: str
    status: str
    amount: Decimal
    currency: str
    raw: dict = field(default_factory=dict)


@dataclass
class ProviderStatus:
    status: str
    amount: Decimal
    currency: str
    reference: str


class PaymentProvider(ABC):
    name: str
    supports_refund: bool = False

    @abstractmethod
    def create_payment(self, attempt) -> ProviderPayment:
        """Debe ser idempotente respecto a `attempt.reference`."""

    @abstractmethod
    def verify_event(self, headers, body: bytes) -> ProviderEvent:
        """Valida autenticidad y devuelve el evento normalizado; lanza InvalidWebhook si no es auténtico,
        o ProviderUnavailable si el proveedor no recibe webhooks (p. ej. transferencia bancaria)."""

    @abstractmethod
    def get_status(self, attempt) -> ProviderStatus:
        """Consulta al proveedor (reconciliación). Puede devolver siempre PENDING si no hay nada que consultar."""

    def refund(self, attempt, amount: Decimal) -> dict:
        raise RefundNotSupported(f"{self.name} no soporta devoluciones")


# Solo estos campos se persisten de un evento; nada de datos de tarjeta ni secretos.
SAFE_PAYLOAD_KEYS = ("event_id", "reference", "status", "amount", "currency", "external_id")


def sanitize_payload(raw: dict) -> dict:
    return {k: str(raw[k])[:128] for k in SAFE_PAYLOAD_KEYS if k in raw}
