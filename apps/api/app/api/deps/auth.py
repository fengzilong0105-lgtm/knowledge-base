from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db.models.user import User
from app.db.session import get_db
from app.services.user_context import resolve_workspace_id

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class CurrentUser:
    id: int
    email: str
    display_name: str
    workspace_id: int
    status: str
    identity_provider: str
    auth_bypass: bool = False


def _resolve_workspace_id(db: Session, user_id: int) -> int:
    return resolve_workspace_id(db, user_id)


def _user_to_current(user: User, *, workspace_id: int, auth_bypass: bool = False) -> CurrentUser:
    return CurrentUser(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        workspace_id=workspace_id,
        status=user.status,
        identity_provider=user.identity_provider,
        auth_bypass=auth_bypass,
    )


def _load_user_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


def _bypass_current_user(db: Session) -> CurrentUser:
    settings = get_settings()
    user = db.get(User, settings.auth_default_user_id)
    if user and user.status == "active":
        workspace_id = _resolve_workspace_id(db, user.id)
        return _user_to_current(user, workspace_id=workspace_id, auth_bypass=True)

    return CurrentUser(
        id=settings.auth_default_user_id,
        email="system@local",
        display_name="System",
        workspace_id=settings.auth_default_workspace_id,
        status="active",
        identity_provider="local",
        auth_bypass=True,
    )


def get_current_user(
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    settings = get_settings()
    if not settings.auth_enabled:
        return _bypass_current_user(db)

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user_id = int(payload["sub"])
    user = _load_user_or_404(db, user_id)
    if user.status != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User disabled")

    workspace_id = int(payload.get("wid") or _resolve_workspace_id(db, user.id))
    return _user_to_current(user, workspace_id=workspace_id)


def get_optional_current_user(
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser | None:
    settings = get_settings()
    if not settings.auth_enabled:
        return _bypass_current_user(db)
    if credentials is None:
        return None
    return get_current_user(db=db, credentials=credentials)
