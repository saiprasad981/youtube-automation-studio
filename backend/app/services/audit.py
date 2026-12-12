from __future__ import annotations

from typing import Any
from sqlalchemy.orm import Session
from app.models.entities import AuditLog


def record_audit(
    db: Session,
    action: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
    details: dict[str, Any] | None = None,
    actor: str = "local_user",
    ip_address: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details_json=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    return entry
