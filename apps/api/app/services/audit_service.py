from __future__ import annotations

from fastapi import Request
from kb_shared.enums import AuditAction
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.audit_log import AuditLog
from app.db.models.user import User
from app.schemas.audit import AuditLogListItem, PaginatedAuditLogs
from app.services.policy import AccessContext, enforce_workspace_admin


def client_ip(request: Request | None) -> str | None:
    if request is None:
        return None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45]
    if request.client:
        return request.client.host[:45]
    return None


def log_audit(
    db: Session,
    *,
    workspace_id: int,
    action: str | AuditAction,
    resource_type: str,
    resource_id: str | int | None = None,
    actor_user_id: int | None = None,
    detail: dict | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        workspace_id=workspace_id,
        actor_user_id=actor_user_id,
        action=str(action),
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        detail=detail or {},
        ip_address=ip_address,
    )
    db.add(entry)
    return entry


def log(
    db: Session,
    ctx: AccessContext,
    action: str | AuditAction,
    resource_type: str,
    resource_id: str | int | None = None,
    *,
    detail: dict | None = None,
    ip_address: str | None = None,
    actor_user_id: int | None = None,
) -> AuditLog:
    return log_audit(
        db,
        workspace_id=ctx.workspace_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        actor_user_id=ctx.user_id if actor_user_id is None else actor_user_id,
        detail=detail,
        ip_address=ip_address,
    )


def list_audit_logs(
    db: Session,
    ctx: AccessContext,
    *,
    skip: int = 0,
    limit: int = 50,
    action: str | None = None,
    resource_type: str | None = None,
    actor_user_id: int | None = None,
) -> PaginatedAuditLogs:
    enforce_workspace_admin(ctx)

    base = select(AuditLog).where(AuditLog.workspace_id == ctx.workspace_id)
    if action:
        base = base.where(AuditLog.action == action)
    if resource_type:
        base = base.where(AuditLog.resource_type == resource_type)
    if actor_user_id is not None:
        base = base.where(AuditLog.actor_user_id == actor_user_id)

    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(base.order_by(AuditLog.created_at.desc()).offset(skip).limit(limit)).all()

    actor_ids = {row.actor_user_id for row in rows if row.actor_user_id is not None}
    actor_names: dict[int, str] = {}
    if actor_ids:
        users = db.scalars(select(User).where(User.id.in_(actor_ids))).all()
        actor_names = {user.id: user.display_name for user in users}

    items = [
        AuditLogListItem(
            id=row.id,
            workspace_id=row.workspace_id,
            actor_user_id=row.actor_user_id,
            actor_display_name=actor_names.get(row.actor_user_id) if row.actor_user_id else None,
            action=row.action,
            resource_type=row.resource_type,
            resource_id=row.resource_id,
            detail=row.detail or {},
            ip_address=row.ip_address,
            created_at=row.created_at.isoformat() if row.created_at else "",
        )
        for row in rows
    ]
    return PaginatedAuditLogs(items=items, total=total)
