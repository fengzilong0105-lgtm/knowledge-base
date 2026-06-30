from __future__ import annotations

from datetime import UTC, datetime

from fastapi import HTTPException, status
from kb_shared.enums import IdentityProvider, UserStatus
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    AuthConfigurationError,
    create_access_token,
    decode_access_token_workspace_id,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    refresh_token_expires_at,
    verify_password,
)
from app.db.models.refresh_token import RefreshToken
from app.db.models.user import User
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserMeResponse,
    UserResponse,
)
from app.services.org_bootstrap import provision_user_org
from app.services.user_context import resolve_workspace_id, user_belongs_to_workspace
from app.services import workspace_service
from kb_shared.enums import AuditAction, AuditResourceType
from app.services import audit_service


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _ensure_auth_ready() -> None:
    settings = get_settings()
    if not settings.auth_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AUTH_ENABLED=false，认证接口已禁用。请在 .env 中设置 AUTH_ENABLED=true。",
        )
    try:
        from app.core.security import _require_jwt_secret

        _require_jwt_secret()
    except AuthConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


def _issue_tokens(db: Session, user: User, *, workspace_id: int) -> TokenResponse:
    access_token, expires_in = create_access_token(
        user_id=user.id,
        email=user.email,
        workspace_id=workspace_id,
    )
    refresh_plain = new_refresh_token()
    refresh = RefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(refresh_plain),
        expires_at=refresh_token_expires_at(),
    )
    db.add(refresh)
    db.commit()
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_plain,
        expires_in=expires_in,
    )


def register_user(db: Session, payload: RegisterRequest) -> TokenResponse:
    _ensure_auth_ready()
    settings = get_settings()
    if not settings.auth_allow_registration:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Registration is disabled")

    email = _normalize_email(str(payload.email))
    existing = db.scalar(select(User.id).where(func.lower(User.email) == email))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User(
        email=email,
        display_name=payload.display_name.strip(),
        password_hash=hash_password(payload.password),
        identity_provider=IdentityProvider.LOCAL.value,
        status=UserStatus.ACTIVE.value,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    workspace_id, _project_id = provision_user_org(
        db,
        user.id,
        display_name=user.display_name,
        email=user.email,
    )
    return _issue_tokens(db, user, workspace_id=workspace_id)


def login_user(db: Session, payload: LoginRequest, *, ip_address: str | None = None) -> TokenResponse:
    _ensure_auth_ready()
    settings = get_settings()
    email = _normalize_email(str(payload.email))
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if user.status != UserStatus.ACTIVE.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User disabled")

    workspace_id = resolve_workspace_id(db, user.id)
    tokens = _issue_tokens(db, user, workspace_id=workspace_id)
    audit_service.log_audit(
        db,
        workspace_id=workspace_id,
        action=AuditAction.AUTH_LOGIN,
        resource_type=AuditResourceType.AUTH,
        resource_id=user.id,
        actor_user_id=user.id,
        detail={"email": user.email},
        ip_address=ip_address,
    )
    db.commit()
    return tokens


def refresh_tokens(
    db: Session,
    refresh_token: str,
    *,
    access_token: str | None = None,
) -> TokenResponse:
    _ensure_auth_ready()
    token_hash = hash_refresh_token(refresh_token)
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if record is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    now = datetime.now(UTC)
    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if record.revoked_at is not None or expires_at <= now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired or revoked")

    user = db.get(User, record.user_id)
    if user is None or user.status != UserStatus.ACTIVE.value:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User unavailable")

    record.revoked_at = now
    workspace_id = resolve_workspace_id(db, user.id)
    if access_token:
        preferred = decode_access_token_workspace_id(access_token)
        if preferred is not None and user_belongs_to_workspace(db, user.id, preferred):
            workspace_id = preferred
    return _issue_tokens(db, user, workspace_id=workspace_id)


def switch_workspace(db: Session, user_id: int, workspace_id: int) -> TokenResponse:
    _ensure_auth_ready()
    if not user_belongs_to_workspace(db, user_id, workspace_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    user = db.get(User, user_id)
    if user is None or user.status != UserStatus.ACTIVE.value:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User unavailable")
    return _issue_tokens(db, user, workspace_id=workspace_id)


def logout_user(db: Session, refresh_token: str | None, *, ip_address: str | None = None) -> None:
    if not refresh_token:
        return
    token_hash = hash_refresh_token(refresh_token)
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if record is None or record.revoked_at is not None:
        return
    record.revoked_at = datetime.now(UTC)
    user = db.get(User, record.user_id)
    if user is not None:
        workspace_id = resolve_workspace_id(db, user.id)
        audit_service.log_audit(
            db,
            workspace_id=workspace_id,
            action=AuditAction.AUTH_LOGOUT,
            resource_type=AuditResourceType.AUTH,
            resource_id=user.id,
            actor_user_id=user.id,
            detail={"email": user.email},
            ip_address=ip_address,
        )
    db.commit()


def user_to_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        identity_provider=user.identity_provider,
        status=user.status,
        created_at=user.created_at,
    )


def build_me_response(
    user: User,
    *,
    workspace_id: int,
    workspace_role: str | None,
    projects: list,
    workspaces: list,
    auth_bypass: bool,
) -> UserMeResponse:
    settings = get_settings()
    base = user_to_response(user)
    return UserMeResponse(
        **base.model_dump(),
        workspace_id=workspace_id,
        workspace_role=workspace_role,
        workspaces=workspaces,
        projects=projects,
        auth_enabled=settings.auth_enabled,
        auth_bypass=auth_bypass,
    )
