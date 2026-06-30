from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt

from app.core.config import get_settings

JWT_ALGORITHM = "HS256"
TOKEN_TYPE_ACCESS = "access"
TOKEN_TYPE_REFRESH = "refresh"


class AuthConfigurationError(RuntimeError):
    pass


def hash_password(password: str) -> str:
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def _require_jwt_secret() -> str:
    settings = get_settings()
    secret = settings.jwt_secret.strip()
    if not secret or secret == "change-me-in-production":
        raise AuthConfigurationError(
            "JWT_SECRET 未配置或使用默认值。请在 .env 中设置 JWT_SECRET 后再启用 AUTH_ENABLED。"
        )
    return secret


def create_access_token(
    *,
    user_id: int,
    email: str,
    workspace_id: int,
) -> tuple[str, int]:
    settings = get_settings()
    expires_minutes = max(1, settings.jwt_access_expire_minutes)
    expires_delta = timedelta(minutes=expires_minutes)
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "email": email,
        "wid": workspace_id,
        "type": TOKEN_TYPE_ACCESS,
        "iat": now,
        "exp": now + expires_delta,
    }
    if settings.auth_enabled:
        token = jwt.encode(payload, _require_jwt_secret(), algorithm=JWT_ALGORITHM)
    else:
        token = jwt.encode(payload, settings.jwt_secret or "dev", algorithm=JWT_ALGORITHM)
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    secret = _require_jwt_secret() if settings.auth_enabled else (settings.jwt_secret or "dev")
    try:
        payload = jwt.decode(token, secret, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise ValueError("Invalid or expired access token") from exc
    if payload.get("type") != TOKEN_TYPE_ACCESS:
        raise ValueError("Invalid token type")
    return payload


def decode_access_token_workspace_id(token: str) -> int | None:
    """Read wid from access token without enforcing expiry (for token refresh)."""
    settings = get_settings()
    secret = _require_jwt_secret() if settings.auth_enabled else (settings.jwt_secret or "dev")
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],
            options={"verify_exp": False},
        )
    except jwt.PyJWTError:
        return None
    if payload.get("type") != TOKEN_TYPE_ACCESS:
        return None
    wid = payload.get("wid")
    if wid is None:
        return None
    try:
        return int(wid)
    except (TypeError, ValueError):
        return None


def refresh_token_expires_at() -> datetime:
    settings = get_settings()
    days = max(1, settings.jwt_refresh_expire_days)
    return datetime.now(UTC) + timedelta(days=days)
