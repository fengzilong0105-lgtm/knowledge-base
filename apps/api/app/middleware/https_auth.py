from __future__ import annotations

import logging

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_AUTH_PATHS = ("/auth/login", "/auth/register", "/auth/refresh")


class HttpsAuthMiddleware(BaseHTTPMiddleware):
    """团队模式下可要求认证相关接口经 HTTPS 访问（支持反向代理 X-Forwarded-Proto）。"""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        settings = get_settings()
        if not settings.auth_enabled or not settings.require_https:
            return await call_next(request)

        path = request.url.path
        if path not in _AUTH_PATHS:
            return await call_next(request)

        forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
        scheme = forwarded_proto or request.url.scheme
        if scheme == "https":
            return await call_next(request)

        client_host = request.client.host if request.client else ""
        if client_host in {"127.0.0.1", "::1", "localhost"}:
            logger.warning(
                "Auth request over HTTP from loopback (%s %s). "
                "Use Web HTTPS + /api proxy, or enable API SSL.",
                request.method,
                path,
            )
            return await call_next(request)

        return JSONResponse(
            status_code=403,
            content={"detail": "认证接口须通过 HTTPS 访问"},
        )
