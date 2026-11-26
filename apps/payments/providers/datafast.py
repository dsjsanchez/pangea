"""Adaptador Datafast: NO IMPLEMENTADO.

Bloqueado hasta contar con documentación oficial, credenciales sandbox y homologación (ver DECISIONS.md).
No se inventan endpoints, formatos de firma ni campos del contrato.
"""

from .base import PaymentProvider, ProviderUnavailable


class DatafastProvider(PaymentProvider):
    name = "datafast"

    def __init__(self):
        self._blocked()

    def _blocked(self):
        raise ProviderUnavailable("Datafast no está habilitado: falta contrato, credenciales sandbox y homologación.")

    def create_payment(self, attempt):
        self._blocked()

    def verify_event(self, headers, body):
        self._blocked()

    def get_status(self, attempt):
        self._blocked()
