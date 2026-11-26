from .base import SourceAdapter
from .fixture import FixtureSourceAdapter
from .synthetic import SyntheticSourceAdapter

ADAPTERS: dict[str, type[SourceAdapter]] = {
    "fixture": FixtureSourceAdapter,
    "synthetic": SyntheticSourceAdapter,
    # Adaptadores reales (Supermaxi, Mi Comisariato): pendientes de autorización y acceso documentado.
}


def get_adapter(name: str, config: dict) -> SourceAdapter:
    return ADAPTERS[name](config)
