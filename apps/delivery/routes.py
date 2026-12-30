import json
import logging
from dataclasses import dataclass
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings

from apps.common.exceptions import DomainError, ProviderError

logger = logging.getLogger(__name__)
ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"


@dataclass(frozen=True)
class RouteDistance:
    meters: int
    origin: tuple[Decimal, Decimal]
    destination: tuple[Decimal, Decimal]


def coordinates(market, address):
    if market.latitude is None or market.longitude is None:
        raise DomainError("El administrador debe configurar la ubicación del mercado.", code="market_location_missing")
    if address.latitude is None or address.longitude is None:
        raise DomainError("Selecciona la ubicación de entrega en el mapa.", code="delivery_location_missing")
    return (market.latitude, market.longitude), (address.latitude, address.longitude)


def compute_route_distance(market, address) -> RouteDistance:
    origin, destination = coordinates(market, address)
    if not settings.GOOGLE_ROUTES_API_KEY:
        raise ProviderError("El servicio de rutas no está configurado.", code="routes_not_configured")

    def waypoint(point):
        return {"location": {"latLng": {"latitude": float(point[0]), "longitude": float(point[1])}}}

    request = Request(
        ROUTES_URL,
        data=json.dumps({"origin": waypoint(origin), "destination": waypoint(destination), "travelMode": "DRIVE"}).encode(),
        headers={
            "Content-Type": "application/json",
            "X-Goog-Api-Key": settings.GOOGLE_ROUTES_API_KEY,
            "X-Goog-FieldMask": "routes.distanceMeters",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=8) as response:
            data = json.load(response)
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
        logger.warning("Google Routes no pudo calcular la ruta.")
        raise ProviderError("No se pudo calcular la ruta. Inténtalo nuevamente.", code="routes_unavailable")

    routes = data.get("routes") if isinstance(data, dict) else None
    if not isinstance(routes, list):
        raise ProviderError("La respuesta del servicio de rutas es inválida.", code="routes_invalid_response")
    if not routes:
        raise DomainError("No hay una ruta de entrega para esa ubicación.", code="delivery_route_not_found")
    meters = routes[0].get("distanceMeters") if isinstance(routes[0], dict) else None
    if not isinstance(meters, int) or isinstance(meters, bool) or meters < 0:
        raise ProviderError("La respuesta del servicio de rutas es inválida.", code="routes_invalid_response")
    return RouteDistance(meters=meters, origin=origin, destination=destination)
