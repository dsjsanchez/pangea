"""Hook de drf-spectacular: documenta el formato de error uniforme {code, message, details}."""

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
ERROR_REF = {"$ref": "#/components/schemas/ApiError"}
DESCRIPTIONS = {
    "400": "Validación fallida",
    "401": "No autenticado o credenciales inválidas",
    "403": "Sin permiso",
    "404": "Recurso inexistente o no accesible para el usuario",
    "409": "Conflicto: stock, cotización vencida/cambiada, estado o idempotencia",
    "429": "Límite de solicitudes excedido",
}
CONFLICT_PREFIXES = ("/api/v1/cart", "/api/v1/orders", "/api/v1/checkout")


def _error(code):
    return {
        "description": DESCRIPTIONS[code],
        "content": {"application/json": {"schema": ERROR_REF}},
    }


def add_error_responses(result, generator, request, public):
    result.setdefault("components", {}).setdefault("schemas", {})["ApiError"] = {
        "type": "object",
        "required": ["code", "message", "details"],
        "properties": {
            "code": {"type": "string", "example": "validation_error"},
            "message": {"type": "string"},
            "details": {"type": "object", "additionalProperties": True},
        },
    }
    for path, item in result.get("paths", {}).items():
        for method, op in item.items():
            if method not in HTTP_METHODS:
                continue
            codes = ["429"]
            if method != "get" or "{" in path:
                codes.append("400")
            if op.get("security"):
                codes += ["401", "403"]
            if "{" in path:
                codes.append("404")
            if method != "get" and path.startswith(CONFLICT_PREFIXES):
                codes.append("409")
            responses = op.setdefault("responses", {})
            for code in codes:
                responses.setdefault(code, _error(code))
    return result
