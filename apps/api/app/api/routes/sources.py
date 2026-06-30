from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.knowledge import (
    KnowledgeSourceCreate,
    KnowledgeSourceResponse,
    KnowledgeSourceUpdate,
    PaginatedSources,
    SourceConfig,
)
from app.services import knowledge as knowledge_service
from app.services.policy import AccessContext, get_access_context
from app.services.storage import storage_service
from kb_shared.enums import SourceType
from kb_shared.image_utils import IMAGE_EXTENSIONS, is_image_path

router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("", response_model=PaginatedSources)
def list_sources(
    project_id: int | None = Query(default=None),
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> PaginatedSources:
    items, total = knowledge_service.list_sources(
        db, ctx, project_id=project_id, skip=skip, limit=limit
    )
    return PaginatedSources(items=items, total=total)


@router.post("", response_model=KnowledgeSourceResponse, status_code=status.HTTP_201_CREATED)
def create_source(
    payload: KnowledgeSourceCreate,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> KnowledgeSourceResponse:
    source = knowledge_service.create_source(db, ctx, payload)
    return knowledge_service.build_source_response(source)


@router.post("/upload", response_model=KnowledgeSourceResponse, status_code=status.HTTP_201_CREATED)
async def create_source_from_upload(
    title: str = Form(...),
    file: UploadFile = File(...),
    description: str | None = Form(None),
    project_id: int | None = Form(None),
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> KnowledgeSourceResponse:
    file_info = storage_service.save_upload(file)
    payload = KnowledgeSourceCreate(
        title=title,
        source_type=SourceType.FILE,
        project_id=project_id,
        description=description,
        config=SourceConfig(**{k: v for k, v in file_info.items() if k != "stored_path"}),
    )
    source = knowledge_service.create_source(db, ctx, payload)
    return knowledge_service.build_source_response(source)


@router.post("/upload-image", response_model=KnowledgeSourceResponse, status_code=status.HTTP_201_CREATED)
async def create_source_from_image_upload(
    title: str = Form(...),
    file: UploadFile = File(...),
    description: str | None = Form(None),
    project_id: int | None = Form(None),
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> KnowledgeSourceResponse:
    filename = file.filename or "image.png"
    suffix = Path(filename).suffix.lower()
    if suffix not in IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported image format: {suffix or 'unknown'}",
        )

    file_info = storage_service.save_upload(file)
    stored_path = Path(str(file_info["stored_path"]))
    if not is_image_path(stored_path):
        storage_service.delete_file(str(file_info["file_path"]))
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid image file")

    payload = KnowledgeSourceCreate(
        title=title,
        source_type=SourceType.IMAGE,
        project_id=project_id,
        description=description,
        config=SourceConfig(**{k: v for k, v in file_info.items() if k != "stored_path"}),
    )
    source = knowledge_service.create_source(db, ctx, payload)
    return knowledge_service.build_source_response(source)


@router.get("/{source_id}", response_model=KnowledgeSourceResponse)
def get_source(
    source_id: int,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> KnowledgeSourceResponse:
    return knowledge_service.get_source_response(db, ctx, source_id)


@router.patch("/{source_id}", response_model=KnowledgeSourceResponse)
def update_source(
    source_id: int,
    payload: KnowledgeSourceUpdate,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> KnowledgeSourceResponse:
    source = knowledge_service.update_source(db, ctx, source_id, payload)
    return knowledge_service.get_source_response(db, ctx, source.id)


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(
    source_id: int,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> None:
    knowledge_service.delete_source(db, ctx, source_id)
