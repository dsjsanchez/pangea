from .models import AuditLog


def record_audit(actor, action: str, entity, metadata: dict | None = None) -> AuditLog:
    """Registra una acción. `entity` es una instancia de modelo; `actor` puede ser None (sistema)."""
    if actor is not None and not getattr(actor, "pk", None):
        actor = None
    return AuditLog.objects.create(
        actor=actor,
        action=action,
        entity_type=entity._meta.label,
        entity_id=str(entity.pk),
        metadata=metadata or {},
    )
