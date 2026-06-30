from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models.workspace import WorkspaceMember
from kb_shared.enums import WorkspaceRole


def resolve_workspace_id(db: Session, user_id: int) -> int:
    """Default workspace for login: prefer a workspace the user owns, else earliest membership."""
    owned = db.scalar(
        select(WorkspaceMember.workspace_id)
        .where(
            WorkspaceMember.user_id == user_id,
            WorkspaceMember.role == WorkspaceRole.OWNER.value,
        )
        .order_by(WorkspaceMember.workspace_id)
        .limit(1)
    )
    if owned is not None:
        return int(owned)

    membership = db.scalar(
        select(WorkspaceMember.workspace_id)
        .where(WorkspaceMember.user_id == user_id)
        .order_by(WorkspaceMember.workspace_id)
        .limit(1)
    )
    if membership is not None:
        return int(membership)
    return get_settings().auth_default_workspace_id


def user_belongs_to_workspace(db: Session, user_id: int, workspace_id: int) -> bool:
    role = db.scalar(
        select(WorkspaceMember.role).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    return role is not None
