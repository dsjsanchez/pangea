from rest_framework.permissions import BasePermission


class IsSupplier(BasePermission):
    message = "Esta acción requiere una cuenta de proveedor."

    def has_permission(self, request, view) -> bool:
        return bool(request.user and request.user.is_authenticated and hasattr(request.user, "store"))
