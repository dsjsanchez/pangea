from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

OPERATOR = {
    "catalog": {
        "category": ["view", "add", "change"],
        "product": ["view", "add", "change"],
        "offer": ["view", "add", "change"],
        "store": ["view"],
        "pricehistory": ["view"],
    },
    "inventory": {"inventory": ["view", "add", "change"], "stockmovement": ["view"]},
    "orders": {
        "order": ["view", "change"],
        "orderitem": ["view"],
        "orderstatushistory": ["view"],
        "quote": ["view"],
    },
    "delivery": {
        "delivery": ["view", "change"],
        "deliveryevent": ["view", "add"],
        "deliveryzone": ["view"],
    },
    "payments": {"paymentattempt": ["view"], "paymentevent": ["view"]},
    "accounts": {"user": ["view"], "address": ["view"]},
}

ADMINISTRATOR = {
    **OPERATOR,
    "catalog": {
        "category": ["view", "add", "change", "delete"],
        "market": ["view", "add", "change", "delete"],
        "marketproductselection": ["view", "add", "change", "delete"],
        "product": ["view", "add", "change", "delete"],
        "offer": ["view", "add", "change", "delete"],
        "store": ["view", "add", "change"],
        "pricehistory": ["view"],
        "pricingsettings": ["view", "change"],
    },
    "delivery": {
        "delivery": ["view", "change"],
        "deliveryevent": ["view", "add"],
        "deliveryzone": ["view", "add", "change", "delete"],
        "deliverypricing": ["view", "change"],
        "deliverydistancetier": ["view", "add", "change", "delete"],
    },
    "payments": {"paymentattempt": ["view", "refund", "confirm"], "paymentevent": ["view"]},
    "accounts": {"user": ["view", "add", "change"], "address": ["view"]},
    "common": {"auditlog": ["view"]},
}


def _perm_codename(action: str, model: str) -> str:
    # Los permisos personalizados siguen el formato "<accion>_<modelo>" igual que los estándar.
    return f"{action}_{model}"


class Command(BaseCommand):
    help = "Crea/actualiza los grupos Operator, Administrator y Courier con permisos explícitos."

    def handle(self, *args, **options):
        self._sync("Operator", OPERATOR)
        self._sync("Administrator", ADMINISTRATOR)
        Group.objects.get_or_create(name="Courier")  # Rol opcional; sin permisos de admin.
        self.stdout.write(self.style.SUCCESS("Roles sincronizados."))

    def _sync(self, name: str, spec: dict):
        group, _ = Group.objects.get_or_create(name=name)
        perms = []
        for app_label, models in spec.items():
            for model, actions in models.items():
                for action in actions:
                    try:
                        perms.append(
                            Permission.objects.get(
                                content_type__app_label=app_label,
                                codename=_perm_codename(action, model),
                            )
                        )
                    except Permission.DoesNotExist:
                        self.stderr.write(f"Permiso inexistente: {app_label}.{action}_{model}")
        group.permissions.set(perms)
