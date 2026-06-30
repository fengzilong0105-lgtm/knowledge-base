from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.project import Project, ProjectMember
from app.db.models.workspace import Workspace, WorkspaceMember
from app.utils.slug import slugify
from kb_shared.enums import ProjectRole, WorkspaceRole


def ensure_default_org(db: Session) -> tuple[Workspace, Project]:
    workspace = db.scalar(select(Workspace).where(Workspace.slug == "default"))
    if workspace is None:
        workspace = Workspace(name="Default", slug="default")
        db.add(workspace)
        db.flush()

    project = db.scalar(
        select(Project).where(
            Project.workspace_id == workspace.id,
            Project.slug == "personal",
        )
    )
    if project is None:
        project = Project(
            workspace_id=workspace.id,
            name="Personal",
            slug="personal",
            description="默认个人项目",
        )
        db.add(project)
        db.flush()

    db.commit()
    db.refresh(workspace)
    db.refresh(project)
    return workspace, project


def _default_org_has_owner(db: Session, workspace_id: int) -> bool:
    owner_id = db.scalar(
        select(WorkspaceMember.user_id).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.role == WorkspaceRole.OWNER.value,
        )
    )
    return owner_id is not None


def provision_user_org(db: Session, user_id: int, *, display_name: str, email: str) -> tuple[int, int]:
    """First user without an existing owner claims Default/Personal; others get a personal workspace."""
    workspace, project = ensure_default_org(db)

    if not _default_org_has_owner(db, workspace.id):
        db.add(
            WorkspaceMember(
                workspace_id=workspace.id,
                user_id=user_id,
                role=WorkspaceRole.OWNER.value,
            )
        )
        db.add(
            ProjectMember(
                project_id=project.id,
                user_id=user_id,
                role=ProjectRole.PROJECT_OWNER.value,
            )
        )
        db.commit()
        return workspace.id, project.id

    base_slug = slugify(email.split("@")[0] or display_name)
    workspace_slug = f"{base_slug}-ws-{user_id}"
    personal_workspace = Workspace(name=f"{display_name} Workspace", slug=workspace_slug)
    db.add(personal_workspace)
    db.flush()

    personal_project = Project(
        workspace_id=personal_workspace.id,
        name="Main",
        slug="main",
        description=None,
    )
    db.add(personal_project)
    db.flush()

    db.add(
        WorkspaceMember(
            workspace_id=personal_workspace.id,
            user_id=user_id,
            role=WorkspaceRole.OWNER.value,
        )
    )
    db.add(
        ProjectMember(
            project_id=personal_project.id,
            user_id=user_id,
            role=ProjectRole.PROJECT_OWNER.value,
        )
    )
    db.commit()
    return personal_workspace.id, personal_project.id
