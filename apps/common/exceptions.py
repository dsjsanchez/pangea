from django.core.exceptions import PermissionDenied
from django.http import Http404
from rest_framework import exceptions as drf_exceptions
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


class DomainError(Exception):
    """Error de negocio con respuesta HTTP consistente: {code, message, details}."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "domain_error"

    def __init__(self, message: str, code: str | None = None, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        self.details = details or {}


class ConflictError(DomainError):
    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"


class NotFoundError(DomainError):
    status_code = status.HTTP_404_NOT_FOUND
    default_code = "not_found"

    def __init__(self, message: str = "Recurso no encontrado.", code: str | None = None, details=None):
        super().__init__(message, code, details)


class ProviderError(DomainError):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_code = "provider_error"


def _body(code: str, message: str, details=None) -> dict:
    return {"code": code, "message": message, "details": details if details is not None else {}}


_CODES = {
    drf_exceptions.NotAuthenticated: ("not_authenticated", "Autenticación requerida."),
    drf_exceptions.AuthenticationFailed: ("authentication_failed", "Credenciales inválidas."),
    drf_exceptions.PermissionDenied: ("permission_denied", "No tiene permiso para esta acción."),
    drf_exceptions.NotFound: ("not_found", "Recurso no encontrado."),
    drf_exceptions.MethodNotAllowed: ("method_not_allowed", "Método no permitido."),
    drf_exceptions.NotAcceptable: ("not_acceptable", "Formato no aceptable."),
    drf_exceptions.UnsupportedMediaType: ("unsupported_media_type", "Tipo de contenido no soportado."),
    drf_exceptions.ParseError: ("parse_error", "Cuerpo de la petición inválido."),
}


def api_exception_handler(exc, context):
    if isinstance(exc, DomainError):
        return Response(_body(exc.code, exc.message, exc.details), status=exc.status_code)
    if isinstance(exc, Http404):
        exc = drf_exceptions.NotFound()
    elif isinstance(exc, PermissionDenied):
        exc = drf_exceptions.PermissionDenied()

    response = exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, drf_exceptions.ValidationError):
        response.data = _body("validation_error", "Datos inválidos.", response.data)
    elif isinstance(exc, drf_exceptions.Throttled):
        response.data = _body(
            "throttled", "Demasiadas solicitudes.", {"retry_after_seconds": exc.wait}
        )
    elif isinstance(exc, drf_exceptions.APIException):
        for klass, (code, message) in _CODES.items():
            if isinstance(exc, klass):
                response.data = _body(code, message)
                break
        else:
            response.data = _body(exc.default_code, str(exc.detail))
    return response
