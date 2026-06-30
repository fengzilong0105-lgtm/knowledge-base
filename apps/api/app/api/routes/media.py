from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models.document import Document
from app.db.models.knowledge_source import KnowledgeSource
from app.db.session import get_db
from app.services.policy import AccessContext, enforce_source_read, get_access_context

router = APIRouter(prefix="/media", tags=["media"])

ALLOWED_PREFIXES = ("data/uploads/", "data/parsed/")


def _resolve_media_path(relative_path: str) -> Path:
    settings = get_settings()
    normalized = relative_path.replace("\\", "/").lstrip("/")
    if ".." in normalized.split("/"):
        raise HTTPException(status_code=400, detail="Invalid media path")

    if not normalized.startswith(ALLOWED_PREFIXES):
        raise HTTPException(status_code=403, detail="Media path not allowed")

    absolute = (settings.project_root / normalized).resolve()
    uploads_root = (settings.project_root / "data" / "uploads").resolve()
    parsed_root = (settings.project_root / "data" / "parsed").resolve()
    if not (
        str(absolute).startswith(str(uploads_root))
        or str(absolute).startswith(str(parsed_root))
    ):
        raise HTTPException(status_code=403, detail="Media path outside storage root")

    if not absolute.exists() or not absolute.is_file():
        raise HTTPException(status_code=404, detail="Media file not found")
    return absolute


def _resolve_source_for_media_path(db: Session, normalized_path: str) -> KnowledgeSource | None:
    document = db.scalar(
        select(Document)
        .where(Document.file_path == normalized_path)
        .limit(1)
    )
    if document is not None:
        return db.get(KnowledgeSource, document.source_id)

    sources = db.scalars(select(KnowledgeSource)).all()
    for source in sources:
        config = source.config or {}
        config_path = config.get("file_path") or config.get("image_path")
        if config_path and str(config_path).replace("\\", "/").lstrip("/") == normalized_path:
            return source
    return None


@router.get("")
def get_media(
    path: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> FileResponse:
    normalized = path.replace("\\", "/").lstrip("/")
    source = _resolve_source_for_media_path(db, normalized)
    if source is None:
        raise HTTPException(status_code=404, detail="Media file not found")
    enforce_source_read(db, ctx, source.id)
    absolute = _resolve_media_path(path)
    return FileResponse(absolute)
