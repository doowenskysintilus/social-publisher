from __future__ import annotations

from flask import request

from app.extensions import db
from app.models import AuditLog


def audit(
    action: str,
    resource_type: str,
    *,
    user_id: str | None,
    resource_id: str | None = None,
    details: dict | None = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=request.remote_addr[:64] if request and request.remote_addr else None,
        user_agent=request.user_agent.string[:500] if request and request.user_agent else None,
        details=details or {},
    )
    db.session.add(entry)
    return entry
