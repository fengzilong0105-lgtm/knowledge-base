from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.workspace import Workspace, WorkspaceMember
from app.schemas.auth import WorkspaceSummary
from app.schemas.org import WorkspaceCurrentResponse, WorkspaceResponse
from app.services.policy import AccessContext, enforce_workspace_member


def get_workspace(db: Session, workspace_id: int) -> Workspace:
    workspace = db.get(Workspace, workspace_id)
    if workspace is None:
        from fastapi import HTTPException, status

        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    return workspace


def get_current_workspace(db: Session, ctx: AccessContext) -> WorkspaceCurrentResponse:
    enforce_workspace_member(ctx)
    workspace = get_workspace(db, ctx.workspace_id)
    base = WorkspaceResponse.model_validate(workspace)
    return WorkspaceCurrentResponse(
        **base.model_dump(),
        role=ctx.workspace_role,
        auth_bypass=ctx.auth_bypass,
    )


def list_user_workspaces(db: Session, user_id: int) -> list[WorkspaceSummary]:
    rows = db.execute(
        select(Workspace.id, Workspace.name, Workspace.slug, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user_id)
        .order_by(Workspace.id)
    ).all()
    return [
        WorkspaceSummary(
            id=int(workspace_id),
            name=str(name),
            slug=str(slug),
            role=str(role),
        )
        for workspace_id, name, slug, role in rows
    ]
