import uuid
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.tenant import AuditLog, SecurityEvent


def record_audit_log(
    db: Session,
    *,
    organization_id: Optional[uuid.UUID],
    actor_user_id: Optional[uuid.UUID],
    actor_role: Optional[str],
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        details=details or {},
    )
    db.add(entry)
    return entry


def record_security_event(
    db: Session,
    *,
    organization_id: Optional[uuid.UUID],
    user_id: Optional[uuid.UUID],
    event_type: str,
    severity: str = "medium",
    source: str = "api",
    details: Optional[Dict[str, Any]] = None,
) -> SecurityEvent:
    event = SecurityEvent(
        organization_id=organization_id,
        user_id=user_id,
        event_type=event_type,
        severity=severity,
        source=source,
        details=details or {},
    )
    db.add(event)
    return event
