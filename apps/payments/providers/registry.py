from .base import PaymentProvider, ProviderUnavailable
from .datafast import DatafastProvider
from .fake import FakePaymentProvider

_PROVIDERS: dict[str, type[PaymentProvider]] = {
    "fake": FakePaymentProvider,
    "datafast": DatafastProvider,
}


def get_provider(name: str) -> PaymentProvider:
    try:
        return _PROVIDERS[name]()
    except KeyError:
        raise ProviderUnavailable(f"Proveedor desconocido: {name}")
