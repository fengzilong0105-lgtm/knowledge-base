from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.audit import PaginatedAuditLogs
from app.services import audit_service
from app.services.policy import AccessContext, get_access_context

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("", response_model=PaginatedAuditLogs)
def list_audit_logs(
    skip: int = 0,
    limit: int = Query(default=50, ge=1, le=200),
    action: str | None = None,
    resource_type: str | None = None,
    actor_user_id: int | None = None,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> PaginatedAuditLogs:
    return audit_service.list_audit_logs(
        db,
        ctx,
        skip=skip,
        limit=limit,
        action=action,
        resource_type=resource_type,
        actor_user_id=actor_user_id,
    )
