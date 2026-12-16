from .base import PaymentProvider, ProviderUnavailable
from .fake import FakePaymentProvider
from .transfer import TransferPaymentProvider

_PROVIDERS: dict[str, type[PaymentProvider]] = {
    "fake": FakePaymentProvider,
    "transfer": TransferPaymentProvider,
}


def get_provider(name: str) -> PaymentProvider:
    try:
        return _PROVIDERS[name]()
    except KeyError:
        raise ProviderUnavailable(f"Proveedor desconocido: {name}")
