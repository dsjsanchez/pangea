import ipaddress
import socket
from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlparse

MAX_PRICE = Decimal("1000000")
UNIT_ALIASES = {"u": "unidad", "und": "unidad", "unidad": "unidad", "kg": "kg", "lt": "l", "l": "l", "litro": "l", "g": "g", "gr": "g"}
AVAILABLE_VALUES = {"available", "in_stock", "instock", "true", "1", "disponible"}
UNAVAILABLE_VALUES = {"unavailable", "out_of_stock", "outofstock", "false", "0", "agotado"}


class RejectedRecord(ValueError):
    """Registro inválido: se cuenta como rechazado y no detiene la corrida."""


class SourceFetchError(Exception):
    """Fallo al obtener datos de la fuente. `transient=True` habilita reintentos con backoff."""

    def __init__(self, message: str, transient: bool = True):
        super().__init__(message)
        self.transient = transient


@dataclass(frozen=True)
class NormalizedOffer:
    external_id: str
    name: str
    price: Decimal
    availability: str
    brand: str = ""
    unit: str = ""
    barcode: str = ""
    source_url: str = ""
    category_path: tuple[str, ...] = ()


class SourceAdapter(ABC):
    """fetch -> páginas crudas; parse -> registros (dict); normalize -> NormalizedOffer o RejectedRecord."""

    def __init__(self, config: dict):
        self.config = config or {}

    @abstractmethod
    def fetch(self) -> Iterator[Any]:
        """Itera páginas crudas. Si el iterador termina sin error, la corrida se considera COMPLETA."""

    @abstractmethod
    def parse(self, page: Any) -> Iterable[dict]:
        ...

    def normalize(self, record: dict) -> NormalizedOffer:
        return normalize_record(record)


def normalize_record(record: dict) -> NormalizedOffer:
    external_id = str(record.get("external_id", "")).strip()
    if not external_id or len(external_id) > 100:
        raise RejectedRecord("external_id ausente o demasiado largo")
    name = str(record.get("name", "")).strip()
    if not name or len(name) > 255:
        raise RejectedRecord("nombre ausente o demasiado largo")
    currency = str(record.get("currency", "USD")).upper()
    if currency != "USD":
        raise RejectedRecord(f"moneda no soportada: {currency}")
    try:
        price = Decimal(str(record.get("price"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise RejectedRecord("precio inválido")
    if not price.is_finite() or price < 0 or price > MAX_PRICE:
        raise RejectedRecord("precio fuera de rango")
    raw_availability = str(record.get("availability", "")).strip().lower()
    if raw_availability in AVAILABLE_VALUES:
        availability = "AVAILABLE"
    elif raw_availability in UNAVAILABLE_VALUES:
        availability = "UNAVAILABLE"
    else:
        availability = "UNKNOWN"
    unit = str(record.get("unit", "")).strip().lower()
    unit = UNIT_ALIASES.get(unit, unit)[:32]
    url = str(record.get("source_url", "")).strip()
    if not (url.startswith(("http://", "https://")) and len(url) <= 500):
        url = ""
    path = record.get("category_path") or []
    return NormalizedOffer(
        external_id=external_id,
        name=name,
        price=price,
        availability=availability,
        brand=str(record.get("brand", "")).strip()[:120],
        unit=unit,
        barcode=str(record.get("barcode", "")).strip()[:32],
        source_url=url,
        category_path=tuple(str(p).strip()[:120] for p in path if str(p).strip())[:3],
    )


def assert_public_http_url(url: str, allowed_hosts: Iterable[str]) -> None:
    """Defensa SSRF para adaptadores reales: solo hosts permitidos y que no resuelvan a redes internas."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise SourceFetchError("URL no permitida", transient=False)
    if parsed.hostname not in set(allowed_hosts):
        raise SourceFetchError("Host fuera de la lista permitida", transient=False)
    for info in socket.getaddrinfo(parsed.hostname, None):
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise SourceFetchError("El host resuelve a una red interna", transient=False)
