from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps.auth import CurrentUser, get_current_user
from app.db.session import get_db
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    ProjectSummary,
    RefreshRequest,
    RegisterRequest,
    SwitchWorkspaceRequest,
    TokenResponse,
    UserMeResponse,
)
from app.services import auth_service, project_service, workspace_service
from app.services.audit_service import client_ip
from app.services.policy import AccessContext, get_access_context

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return auth_service.register_user(db, payload)


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return auth_service.login_user(db, payload, ip_address=client_ip(request))


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return auth_service.refresh_tokens(
        db,
        payload.refresh_token,
        access_token=payload.access_token,
    )


@router.post("/switch-workspace", response_model=TokenResponse)
def switch_workspace(
    payload: SwitchWorkspaceRequest,
    current: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TokenResponse:
    return auth_service.switch_workspace(db, current.id, payload.workspace_id)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    payload: LogoutRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> None:
    auth_service.logout_user(db, payload.refresh_token, ip_address=client_ip(request))


@router.get("/me", response_model=UserMeResponse)
def me(
    current: CurrentUser = Depends(get_current_user),
    ctx: AccessContext = Depends(get_access_context),
    db: Session = Depends(get_db),
) -> UserMeResponse:
    from app.db.models.user import User

    user = db.get(User, current.id)
    if user is None:
        if current.auth_bypass:
            return UserMeResponse(
                id=current.id,
                email=current.email,
                display_name=current.display_name,
                identity_provider=current.identity_provider,
                status=current.status,
                created_at=datetime.now(UTC),
                workspace_id=current.workspace_id,
                workspace_role=ctx.workspace_role,
                projects=[
                    ProjectSummary(id=p.id, name=p.name, slug=p.slug, role=p.role)
                    for p in project_service.list_projects(db, ctx, limit=100).items
                ],
                auth_enabled=False,
                auth_bypass=True,
            )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    project_items = project_service.list_projects(db, ctx, limit=100).items
    workspaces = workspace_service.list_user_workspaces(db, user.id)
    return auth_service.build_me_response(
        user,
        workspace_id=current.workspace_id,
        workspace_role=ctx.workspace_role,
        workspaces=workspaces,
        projects=[
            ProjectSummary(id=p.id, name=p.name, slug=p.slug, role=p.role) for p in project_items
        ],
        auth_bypass=current.auth_bypass,
    )
