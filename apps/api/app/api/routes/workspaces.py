from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.org import (
    PaginatedProjects,
    ProjectCreateRequest,
    ProjectMemberAddRequest,
    ProjectMemberListResponse,
    ProjectMemberResponse,
    ProjectResponse,
    ProjectUpdateRequest,
    WorkspaceCurrentResponse,
)
from app.services import project_service, workspace_service
from app.services.policy import AccessContext, get_access_context

router = APIRouter(tags=["workspaces"])


@router.get("/workspaces/current", response_model=WorkspaceCurrentResponse)
def get_current_workspace(
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> WorkspaceCurrentResponse:
    return workspace_service.get_current_workspace(db, ctx)
