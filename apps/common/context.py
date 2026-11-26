"""Contexto por petición/tarea para logs estructurados."""

from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
order_id_var: ContextVar[str] = ContextVar("order_id", default="-")


def bind_order(order_id) -> None:
    order_id_var.set(str(order_id))
