import logging
from typing import Any

import redis
from fastapi import APIRouter
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import UnexpectedResponse

from kb_shared.vision import get_vision_service

from app.services.llm_factory import get_llm_service

from kb_shared.rq_status import get_queue_stats

from app.core.config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


def _check_redis(url: str) -> dict[str, Any]:
    try:
        client = redis.from_url(
            url,
            socket_connect_timeout=2,
            protocol=2,
        )
        client.ping()
        return {"status": "ok"}
    except Exception as exc:
        logger.warning("Redis health check failed: %s", exc)
        return {"status": "unavailable", "detail": str(exc)}


def _check_qdrant(url: str) -> dict[str, Any]:
    try:
        client = QdrantClient(url=url, timeout=2)
        client.get_collections()
        return {"status": "ok"}
    except UnexpectedResponse as exc:
        logger.warning("Qdrant health check failed: %s", exc)
        return {"status": "unavailable", "detail": str(exc)}
    except Exception as exc:
        logger.warning("Qdrant health check failed: %s", exc)
        return {"status": "unavailable", "detail": str(exc)}


@router.get("/health")
def health() -> dict[str, Any]:
    settings = get_settings()
    llm = get_llm_service()
    vision = get_vision_service()
    return {
        "status": "ok",
        "service": "api",
        "env": settings.app_env,
        "dependencies": {
            "redis": _check_redis(settings.redis_url),
            "qdrant": _check_qdrant(settings.qdrant_url),
            "llm": llm.check_health(),
            "vision": vision.check_health(),
        },
        "queue": get_queue_stats(settings.redis_url, settings.rq_queue_name),
    }
