from __future__ import annotations

from fastapi import HTTPException, status
from kb_shared.enums import ProjectRole, WorkspaceRole
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.project import Project, ProjectMember
from app.db.models.user import User
from app.db.models.workspace import WorkspaceMember
from app.schemas.org import (
    PaginatedProjects,
    ProjectCreateRequest,
    ProjectMemberAddRequest,
    ProjectMemberListResponse,
    ProjectMemberResponse,
    ProjectResponse,
    ProjectUpdateRequest,
)
from app.services.policy import (
    AccessContext,
    enforce_project_delete,
    enforce_project_manage,
    enforce_project_read,
    enforce_workspace_admin,
    enforce_workspace_member,
    get_project_role,
)
from app.utils.slug import slugify
from app.services import audit_service
from kb_shared.enums import AuditAction, AuditResourceType


def _unique_project_slug(db: Session, workspace_id: int, base_slug: str) -> str:
    slug = base_slug
    suffix = 1
    while db.scalar(
        select(Project.id).where(Project.workspace_id == workspace_id, Project.slug == slug)
    ):
        slug = f"{base_slug}-{suffix}"
        suffix += 1
    return slug


def _project_to_response(project: Project, *, role: str | None) -> ProjectResponse:
    data = ProjectResponse.model_validate(project)
    data.role = role
    return data


def list_projects(db: Session, ctx: AccessContext, *, skip: int = 0, limit: int = 50) -> PaginatedProjects:
    enforce_workspace_member(ctx)
    if ctx.auth_bypass or ctx.workspace_role in {WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value}:
        base = select(Project).where(Project.workspace_id == ctx.workspace_id)
    else:
        project_ids = list(ctx.project_roles.keys())
        if not project_ids:
            return PaginatedProjects(items=[], total=0)
        base = select(Project).where(Project.id.in_(project_ids))

    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    projects = db.scalars(base.order_by(Project.created_at.desc()).offset(skip).limit(limit)).all()
    items = [
        _project_to_response(project, role=get_project_role(ctx, project.id))
        for project in projects
    ]
    return PaginatedProjects(items=items, total=total)


def create_project(db: Session, ctx: AccessContext, payload: ProjectCreateRequest) -> ProjectResponse:
    enforce_workspace_admin(ctx)
    base_slug = slugify(payload.slug or payload.name)
    slug = _unique_project_slug(db, ctx.workspace_id, base_slug)
    project = Project(
        workspace_id=ctx.workspace_id,
        name=payload.name.strip(),
        slug=slug,
        description=payload.description,
    )
    db.add(project)
    db.flush()
    db.add(
        ProjectMember(
            project_id=project.id,
            user_id=ctx.user_id,
            role=ProjectRole.PROJECT_OWNER.value,
        )
    )
    audit_service.log(
        db,
        ctx,
        AuditAction.PROJECT_CREATE,
        AuditResourceType.PROJECT,
        resource_id=project.id,
        detail={"name": project.name, "slug": project.slug},
    )
    db.commit()
    db.refresh(project)
    return _project_to_response(project, role=ProjectRole.PROJECT_OWNER.value)


def get_project(db: Session, ctx: AccessContext, project_id: int) -> ProjectResponse:
    role = enforce_project_read(ctx, project_id)
    project = db.get(Project, project_id)
    if project is None or project.workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return _project_to_response(project, role=role)


def update_project(
    db: Session,
    ctx: AccessContext,
    project_id: int,
    payload: ProjectUpdateRequest,
) -> ProjectResponse:
    role = enforce_project_read(ctx, project_id)
    if role not in {ProjectRole.PROJECT_OWNER.value, ProjectRole.PROJECT_ADMIN.value}:
        if ctx.workspace_role not in {WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value}:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Project admin required")

    project = db.get(Project, project_id)
    if project is None or project.workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    if payload.name is not None:
        project.name = payload.name.strip()
    if payload.description is not None:
        project.description = payload.description
    db.commit()
    db.refresh(project)
    return _project_to_response(project, role=role)


def delete_project(db: Session, ctx: AccessContext, project_id: int) -> None:
    enforce_project_delete(ctx, project_id)
    project = db.get(Project, project_id)
    if project is None or project.workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    audit_service.log(
        db,
        ctx,
        AuditAction.PROJECT_DELETE,
        AuditResourceType.PROJECT,
        resource_id=project_id,
        detail={"name": project.name, "slug": project.slug},
    )
    db.delete(project)
    db.commit()


def list_project_members(
    db: Session,
    ctx: AccessContext,
    project_id: int,
) -> ProjectMemberListResponse:
    enforce_project_read(ctx, project_id)
    rows = db.execute(
        select(User.id, User.email, User.display_name, ProjectMember.role)
        .join(ProjectMember, ProjectMember.user_id == User.id)
        .where(ProjectMember.project_id == project_id)
        .order_by(User.display_name)
    ).all()
    items = [
        ProjectMemberResponse(
            user_id=int(user_id),
            email=str(email),
            display_name=str(display_name),
            role=str(role),
        )
        for user_id, email, display_name, role in rows
    ]
    return ProjectMemberListResponse(items=items, total=len(items))


def add_project_member(
    db: Session,
    ctx: AccessContext,
    project_id: int,
    payload: ProjectMemberAddRequest,
) -> ProjectMemberResponse:
    enforce_project_manage(ctx, project_id)
    project = db.get(Project, project_id)
    if project is None or project.workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    in_workspace = db.scalar(
        select(WorkspaceMember.user_id).where(
            WorkspaceMember.workspace_id == ctx.workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if in_workspace is None:
        db.add(
            WorkspaceMember(
                workspace_id=ctx.workspace_id,
                user_id=user.id,
                role=WorkspaceRole.MEMBER.value,
            )
        )

    existing = db.get(ProjectMember, {"project_id": project_id, "user_id": user.id})
    if existing is not None:
        existing.role = payload.role
        role = payload.role
    else:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=user.id,
                role=payload.role,
            )
        )
        role = payload.role

    audit_service.log(
        db,
        ctx,
        AuditAction.PROJECT_MEMBER_ADD,
        AuditResourceType.PROJECT,
        resource_id=project_id,
        detail={
            "user_id": user.id,
            "email": user.email,
            "role": role,
        },
    )
    db.commit()
    return ProjectMemberResponse(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=role,
    )


def remove_project_member(
    db: Session,
    ctx: AccessContext,
    project_id: int,
    user_id: int,
) -> None:
    enforce_project_manage(ctx, project_id)
    membership = db.get(ProjectMember, {"project_id": project_id, "user_id": user_id})
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")

    if membership.role == ProjectRole.PROJECT_OWNER.value:
        owner_count = db.scalar(
            select(func.count())
            .select_from(ProjectMember)
            .where(
                ProjectMember.project_id == project_id,
                ProjectMember.role == ProjectRole.PROJECT_OWNER.value,
            )
        )
        if owner_count is not None and owner_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot remove the last project owner",
            )

    member_user = db.get(User, user_id)
    audit_service.log(
        db,
        ctx,
        AuditAction.PROJECT_MEMBER_REMOVE,
        AuditResourceType.PROJECT,
        resource_id=project_id,
        detail={
            "user_id": user_id,
            "email": member_user.email if member_user else None,
            "role": membership.role,
        },
    )
    db.delete(membership)
    db.commit()
