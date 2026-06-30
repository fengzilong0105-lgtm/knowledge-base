from __future__ import annotations

from dataclasses import dataclass, field, replace

from fastapi import Depends, HTTPException, status
from kb_shared.enums import ProjectRole, WorkspaceRole
from kb_shared.search_filters import SearchFilters
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps.auth import CurrentUser, get_current_user
from app.core.config import get_settings
from app.db.models.knowledge_source import KnowledgeSource
from app.db.models.project import Project, ProjectMember
from app.db.models.workspace import Workspace, WorkspaceMember
from app.db.session import get_db


@dataclass
class AccessContext:
    user_id: int
    workspace_id: int
    workspace_role: str | None
    project_roles: dict[int, str] = field(default_factory=dict)
    auth_bypass: bool = False


def _is_workspace_admin(role: str | None) -> bool:
    return role in {WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value}


def _is_project_admin(role: str | None) -> bool:
    return role in {
        ProjectRole.PROJECT_OWNER.value,
        ProjectRole.PROJECT_ADMIN.value,
    }


def load_access_context(db: Session, current: CurrentUser) -> AccessContext:
    if current.auth_bypass:
        project_roles: dict[int, str] = {}
        projects = db.scalars(
            select(Project.id).where(Project.workspace_id == current.workspace_id)
        ).all()
        for project_id in projects:
            project_roles[int(project_id)] = ProjectRole.PROJECT_OWNER.value
        return AccessContext(
            user_id=current.id,
            workspace_id=current.workspace_id,
            workspace_role=WorkspaceRole.OWNER.value,
            project_roles=project_roles,
            auth_bypass=True,
        )

    user_id = current.id
    workspace_role = db.scalar(
        select(WorkspaceMember.role).where(
            WorkspaceMember.workspace_id == current.workspace_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    if workspace_role is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a workspace member")

    rows = db.execute(
        select(ProjectMember.project_id, ProjectMember.role)
        .join(Project, Project.id == ProjectMember.project_id)
        .where(
            Project.workspace_id == current.workspace_id,
            ProjectMember.user_id == user_id,
        )
    ).all()
    project_roles = {int(project_id): str(role) for project_id, role in rows}

    if _is_workspace_admin(workspace_role):
        admin_projects = db.scalars(
            select(Project.id).where(Project.workspace_id == current.workspace_id)
        ).all()
        for project_id in admin_projects:
            project_roles.setdefault(int(project_id), ProjectRole.PROJECT_ADMIN.value)

    return AccessContext(
        user_id=user_id,
        workspace_id=current.workspace_id,
        workspace_role=str(workspace_role),
        project_roles=project_roles,
        auth_bypass=False,
    )


def get_access_context(
    db: Session = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
) -> AccessContext:
    settings = get_settings()
    if not settings.auth_enabled and current.auth_bypass:
        from app.services.org_bootstrap import ensure_default_org

        ensure_default_org(db)
    return load_access_context(db, current)


def enforce_workspace_member(ctx: AccessContext) -> None:
    if ctx.auth_bypass:
        return
    if ctx.workspace_role is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a workspace member")


def enforce_workspace_admin(ctx: AccessContext) -> None:
    if ctx.auth_bypass:
        return
    if not _is_workspace_admin(ctx.workspace_role):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Workspace admin required")


def get_project_role(ctx: AccessContext, project_id: int) -> str | None:
    return ctx.project_roles.get(project_id)


def enforce_project_read(ctx: AccessContext, project_id: int) -> str:
    role = get_project_role(ctx, project_id)
    if role is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Project access denied")
    return role


def enforce_project_write(ctx: AccessContext, project_id: int) -> str:
    role = enforce_project_read(ctx, project_id)
    if role not in {
        ProjectRole.PROJECT_OWNER.value,
        ProjectRole.PROJECT_ADMIN.value,
        ProjectRole.EDITOR.value,
    }:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Project write access denied")
    return role


def enforce_project_manage(ctx: AccessContext, project_id: int) -> str:
    role = enforce_project_read(ctx, project_id)
    if role != ProjectRole.PROJECT_OWNER.value and not _is_workspace_admin(ctx.workspace_role):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Project owner required")
    return role


def list_readable_project_ids(ctx: AccessContext) -> set[int]:
    return set(ctx.project_roles.keys())


def enforce_project_admin(ctx: AccessContext, project_id: int) -> str:
    role = get_project_role(ctx, project_id)
    if _is_project_admin(role) or _is_workspace_admin(ctx.workspace_role):
        return role or ProjectRole.PROJECT_ADMIN.value
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Project admin required")


def enforce_source_project_scope(
    db: Session,
    ctx: AccessContext,
    source: KnowledgeSource,
) -> None:
    project = db.get(Project, source.project_id)
    if project is None or project.workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge source not found")


def enforce_project_delete(ctx: AccessContext, project_id: int) -> None:
    role = get_project_role(ctx, project_id)
    if role == ProjectRole.PROJECT_OWNER.value or _is_workspace_admin(ctx.workspace_role):
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot delete project")


def allowed_source_ids(db: Session, ctx: AccessContext) -> set[int]:
    readable_projects = list_readable_project_ids(ctx)
    if not readable_projects:
        return set()
    rows = db.scalars(
        select(KnowledgeSource.id).where(KnowledgeSource.project_id.in_(readable_projects))
    ).all()
    return {int(source_id) for source_id in rows}


def enforce_source_read(db: Session, ctx: AccessContext, source_id: int) -> KnowledgeSource:
    source = db.get(KnowledgeSource, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge source not found")
    enforce_source_project_scope(db, ctx, source)
    enforce_project_read(ctx, source.project_id)
    return source


def apply_search_policy(
    db: Session,
    ctx: AccessContext,
    filters: SearchFilters | None,
) -> tuple[SearchFilters, bool]:
    """Return effective filters and whether the query must return no results."""
    base = filters or SearchFilters()
    allowed_projects = list_readable_project_ids(ctx)
    if not allowed_projects:
        return base, True

    allowed_sources = allowed_source_ids(db, ctx)
    if not allowed_sources:
        return base, True

    effective = replace(
        base,
        source_id=None,
        source_ids=None,
        project_ids=None,
    )

    requested_sources: set[int] = set()
    if base.source_id is not None:
        requested_sources.add(base.source_id)
    if base.source_ids:
        requested_sources.update(base.source_ids)

    if requested_sources:
        narrowed_sources = requested_sources & allowed_sources
        if not narrowed_sources:
            return effective, True
        effective.source_ids = sorted(narrowed_sources)
        if len(narrowed_sources) == 1:
            effective.source_id = effective.source_ids[0]
    else:
        effective.source_ids = sorted(allowed_sources)

    requested_projects: set[int] = set(base.project_ids or [])
    if requested_projects:
        narrowed_projects = requested_projects & allowed_projects
        if not narrowed_projects:
            return effective, True
        effective.project_ids = sorted(narrowed_projects)
    else:
        effective.project_ids = sorted(allowed_projects)

    return effective, False
