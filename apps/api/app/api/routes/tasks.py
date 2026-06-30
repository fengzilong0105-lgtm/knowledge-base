from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.knowledge import (
    IngestionTaskCreate,
    IngestionTaskResponse,
    PaginatedTasks,
)
from app.services import knowledge as knowledge_service
from app.services.policy import AccessContext, get_access_context

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=PaginatedTasks)
def list_tasks(
    source_id: int | None = Query(default=None),
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> PaginatedTasks:
    items, total = knowledge_service.list_tasks(
        db, ctx, source_id=source_id, skip=skip, limit=limit
    )
    return PaginatedTasks(
        items=[IngestionTaskResponse.model_validate(i) for i in items],
        total=total,
    )


@router.post("", response_model=IngestionTaskResponse, status_code=201)
def create_task(
    payload: IngestionTaskCreate,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> IngestionTaskResponse:
    task = knowledge_service.create_task(db, ctx, payload)
    return IngestionTaskResponse.model_validate(task)


@router.get("/{task_id}", response_model=IngestionTaskResponse)
def get_task(
    task_id: int,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> IngestionTaskResponse:
    task = knowledge_service.get_task(db, ctx, task_id)
    return IngestionTaskResponse.model_validate(task)
