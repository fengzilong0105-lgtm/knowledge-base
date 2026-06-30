from __future__ import annotations

from fastapi import HTTPException, status
from kb_shared.enums import ProjectRole, SourceStatus, TaskStatus
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.ingestion_task import IngestionTask
from app.db.models.knowledge_source import KnowledgeSource
from app.db.models.project import Project
from app.schemas.knowledge import (
    IngestionTaskCreate,
    IngestionTaskResponse,
    KnowledgeSourceCreate,
    KnowledgeSourceResponse,
    KnowledgeSourceUpdate,
)
from app.services.policy import (
    AccessContext,
    enforce_project_admin,
    enforce_project_read,
    enforce_project_write,
    enforce_source_project_scope,
    list_readable_project_ids,
)
from app.services.queue import get_queue
from app.services import audit_service
from kb_shared.enums import AuditAction, AuditResourceType

_WRITE_ROLES = {
    ProjectRole.PROJECT_OWNER.value,
    ProjectRole.PROJECT_ADMIN.value,
    ProjectRole.EDITOR.value,
}


def _latest_completed_tasks(
    db: Session, source_ids: list[int]
) -> dict[int, IngestionTask]:
    if not source_ids:
        return {}

    tasks = list(
        db.scalars(
            select(IngestionTask)
            .where(
                IngestionTask.source_id.in_(source_ids),
                IngestionTask.status == TaskStatus.COMPLETED.value,
            )
            .order_by(IngestionTask.source_id, IngestionTask.completed_at.desc())
        )
    )
    latest: dict[int, IngestionTask] = {}
    for task in tasks:
        if task.source_id not in latest:
            latest[task.source_id] = task
    return latest


def build_source_response(
    source: KnowledgeSource,
    latest_task: IngestionTask | None = None,
) -> KnowledgeSourceResponse:
    config = source.config or {}
    size_bytes = config.get("size_bytes")
    last_imported_at = None

    if latest_task:
        last_imported_at = latest_task.completed_at
        metadata = latest_task.task_metadata or {}
        if metadata.get("total_bytes") is not None:
            size_bytes = metadata.get("total_bytes")

    return KnowledgeSourceResponse(
        id=source.id,
        project_id=source.project_id,
        created_by_user_id=source.created_by_user_id,
        title=source.title,
        source_type=source.source_type,
        status=source.status,
        sensitivity=source.sensitivity,
        description=source.description,
        config=config,
        created_at=source.created_at,
        updated_at=source.updated_at,
        size_bytes=size_bytes,
        last_imported_at=last_imported_at,
    )


def _resolve_create_project_id(
    db: Session,
    ctx: AccessContext,
    project_id: int | None,
) -> int:
    if project_id is not None:
        project = db.get(Project, project_id)
        if project is None or project.workspace_id != ctx.workspace_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
        enforce_project_write(ctx, project_id)
        return project_id

    personal_id = db.scalar(
        select(Project.id).where(
            Project.workspace_id == ctx.workspace_id,
            Project.slug == "personal",
        )
    )
    if personal_id is not None:
        personal_id = int(personal_id)
        if ctx.project_roles.get(personal_id) in _WRITE_ROLES:
            return personal_id

    for pid, role in ctx.project_roles.items():
        if role in _WRITE_ROLES:
            return int(pid)

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="project_id is required when no writable project is available",
    )


def get_source_for_read(db: Session, ctx: AccessContext, source_id: int) -> KnowledgeSource:
    source = db.get(KnowledgeSource, source_id)
    if not source:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge source not found")
    enforce_source_project_scope(db, ctx, source)
    enforce_project_read(ctx, source.project_id)
    return source


def list_sources(
    db: Session,
    ctx: AccessContext,
    *,
    project_id: int | None = None,
    skip: int = 0,
    limit: int = 50,
) -> tuple[list[KnowledgeSourceResponse], int]:
    readable = list_readable_project_ids(ctx)
    if not readable:
        return [], 0

    if project_id is not None:
        if project_id not in readable:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Project access denied")
        filter_ids = {project_id}
    else:
        filter_ids = readable

    base = select(KnowledgeSource).where(KnowledgeSource.project_id.in_(filter_ids))
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    items = list(
        db.scalars(base.order_by(KnowledgeSource.id.desc()).offset(skip).limit(limit))
    )
    latest_tasks = _latest_completed_tasks(db, [item.id for item in items])
    responses = [
        build_source_response(item, latest_tasks.get(item.id)) for item in items
    ]
    return responses, total


def get_source_response(db: Session, ctx: AccessContext, source_id: int) -> KnowledgeSourceResponse:
    source = get_source_for_read(db, ctx, source_id)
    latest_tasks = _latest_completed_tasks(db, [source.id])
    return build_source_response(source, latest_tasks.get(source.id))


def create_source(
    db: Session,
    ctx: AccessContext,
    payload: KnowledgeSourceCreate,
) -> KnowledgeSource:
    effective_project_id = _resolve_create_project_id(db, ctx, payload.project_id)
    source = KnowledgeSource(
        project_id=effective_project_id,
        created_by_user_id=None if ctx.auth_bypass else ctx.user_id,
        title=payload.title,
        source_type=payload.source_type.value,
        status=SourceStatus.ACTIVE.value,
        description=payload.description,
        config=payload.config.model_dump(exclude_none=True),
    )
    db.add(source)
    db.flush()
    audit_service.log(
        db,
        ctx,
        AuditAction.SOURCE_CREATE,
        AuditResourceType.SOURCE,
        resource_id=source.id,
        detail={
            "title": source.title,
            "source_type": source.source_type,
            "project_id": source.project_id,
        },
    )
    db.commit()
    db.refresh(source)
    return source


def update_source(
    db: Session,
    ctx: AccessContext,
    source_id: int,
    payload: KnowledgeSourceUpdate,
) -> KnowledgeSource:
    source = get_source_for_read(db, ctx, source_id)
    enforce_project_write(ctx, source.project_id)
    if payload.title is not None:
        source.title = payload.title
    if payload.description is not None:
        source.description = payload.description
    if payload.status is not None:
        source.status = payload.status.value
    if payload.config is not None:
        source.config = {**source.config, **payload.config.model_dump(exclude_none=True)}
    db.commit()
    db.refresh(source)
    return source


def delete_source(db: Session, ctx: AccessContext, source_id: int) -> None:
    source = get_source_for_read(db, ctx, source_id)
    enforce_project_admin(ctx, source.project_id)
    audit_service.log(
        db,
        ctx,
        AuditAction.SOURCE_DELETE,
        AuditResourceType.SOURCE,
        resource_id=source.id,
        detail={
            "title": source.title,
            "source_type": source.source_type,
            "project_id": source.project_id,
        },
    )
    db.delete(source)
    db.commit()


def _readable_source_ids(db: Session, ctx: AccessContext) -> set[int]:
    readable_projects = list_readable_project_ids(ctx)
    if not readable_projects:
        return set()
    rows = db.scalars(
        select(KnowledgeSource.id).where(KnowledgeSource.project_id.in_(readable_projects))
    ).all()
    return {int(source_id) for source_id in rows}


def list_tasks(
    db: Session,
    ctx: AccessContext,
    source_id: int | None = None,
    skip: int = 0,
    limit: int = 50,
) -> tuple[list[IngestionTask], int]:
    readable_source_ids = _readable_source_ids(db, ctx)
    if not readable_source_ids:
        return [], 0

    if source_id is not None:
        get_source_for_read(db, ctx, source_id)
        allowed = {source_id}
    else:
        allowed = readable_source_ids

    query = select(IngestionTask).where(IngestionTask.source_id.in_(allowed))
    count_query = select(func.count()).select_from(IngestionTask).where(
        IngestionTask.source_id.in_(allowed)
    )
    total = db.scalar(count_query) or 0
    items = list(
        db.scalars(query.order_by(IngestionTask.id.desc()).offset(skip).limit(limit))
    )
    return items, total


def get_task(db: Session, ctx: AccessContext, task_id: int) -> IngestionTask:
    task = db.get(IngestionTask, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ingestion task not found")
    get_source_for_read(db, ctx, task.source_id)
    return task


def create_task(db: Session, ctx: AccessContext, payload: IngestionTaskCreate) -> IngestionTask:
    source = get_source_for_read(db, ctx, payload.source_id)
    enforce_project_write(ctx, source.project_id)
    if source.status != SourceStatus.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Knowledge source is not active",
        )

    task = IngestionTask(
        source_id=source.id,
        created_by_user_id=None if ctx.auth_bypass else ctx.user_id,
        status=TaskStatus.PENDING.value,
        progress_message="Queued for ingestion",
    )
    db.add(task)
    db.flush()
    audit_service.log(
        db,
        ctx,
        AuditAction.TASK_CREATE,
        AuditResourceType.TASK,
        resource_id=task.id,
        detail={"source_id": source.id, "source_title": source.title},
    )
    db.commit()
    db.refresh(task)

    queue = get_queue()
    job = queue.enqueue(
        "app.tasks.ingestion.run_ingestion_task",
        task.id,
        job_timeout=7200,
    )
    task.rq_job_id = job.id
    db.commit()
    db.refresh(task)
    return task
