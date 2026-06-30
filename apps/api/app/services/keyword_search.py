from __future__ import annotations

from kb_shared.hybrid import score_keyword, tokenize_query
from kb_shared.search_filters import SearchFilters
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.db.models.chunk import Chunk
from app.db.models.document import Document
from app.db.models.knowledge_source import KnowledgeSource


def keyword_search_chunks(
    db: Session,
    query: str,
    *,
    filters: SearchFilters | None = None,
    limit: int = 40,
) -> list[tuple[int, float]]:
    tokens = tokenize_query(query)
    if not tokens:
        return []

    stmt: Select = (
        select(Chunk.id, Chunk.content)
        .join(Document, Chunk.document_id == Document.id)
        .join(KnowledgeSource, Document.source_id == KnowledgeSource.id)
    )
    stmt = _apply_sql_filters(stmt, filters)

    token_conditions = [Chunk.content.ilike(f"%{token}%") for token in tokens]
    stmt = stmt.where(or_(*token_conditions))
    stmt = stmt.order_by(func.length(Chunk.content)).limit(max(limit * 3, limit))

    rows = db.execute(stmt).all()
    scored: list[tuple[int, float]] = []
    for chunk_id, content in rows:
        keyword_score = score_keyword(query, content)
        if keyword_score <= 0:
            continue
        scored.append((int(chunk_id), keyword_score))

    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[:limit]


def _apply_sql_filters(stmt: Select, filters: SearchFilters | None) -> Select:
    if filters is None or filters.is_empty():
        return stmt

    if filters.source_id is not None:
        stmt = stmt.where(KnowledgeSource.id == filters.source_id)
    if filters.source_ids:
        stmt = stmt.where(KnowledgeSource.id.in_(filters.source_ids))
    if filters.source_type:
        stmt = stmt.where(KnowledgeSource.source_type == filters.source_type)
    if filters.source_types:
        stmt = stmt.where(KnowledgeSource.source_type.in_(filters.source_types))
    if filters.modality:
        stmt = stmt.where(Chunk.modality == filters.modality)
    if filters.modalities:
        stmt = stmt.where(Chunk.modality.in_(filters.modalities))
    if filters.document_id is not None:
        stmt = stmt.where(Document.id == filters.document_id)
    if filters.project_ids:
        stmt = stmt.where(KnowledgeSource.project_id.in_(filters.project_ids))
    if filters.project:
        stmt = stmt.where(KnowledgeSource.title == filters.project)

    return stmt


def list_search_filter_options(
    db: Session,
    *,
    readable_project_ids: set[int] | None = None,
    readable_source_ids: set[int] | None = None,
) -> dict[str, list[str] | list[dict[str, str | int]]]:
    source_query = select(KnowledgeSource).where(KnowledgeSource.status == "active")
    if readable_project_ids is not None:
        if not readable_project_ids:
            return {"source_types": [], "modalities": [], "projects": [], "sources": []}
        source_query = source_query.where(KnowledgeSource.project_id.in_(readable_project_ids))
    if readable_source_ids is not None:
        if not readable_source_ids:
            return {"source_types": [], "modalities": [], "projects": [], "sources": []}
        source_query = source_query.where(KnowledgeSource.id.in_(readable_source_ids))

    sources = list(
        db.scalars(source_query.order_by(KnowledgeSource.id.desc()).limit(200))
    )
    source_ids = [source.id for source in sources]

    source_types = sorted({source.source_type for source in sources})
    if source_ids:
        modalities = list(
            db.scalars(
                select(Chunk.modality)
                .join(Document, Chunk.document_id == Document.id)
                .where(Document.source_id.in_(source_ids))
                .distinct()
                .order_by(Chunk.modality)
            )
        )
    else:
        modalities = []
    projects = sorted(
        {
            (source.config or {}).get("project") or source.title
            for source in sources
            if source.title
        }
    )

    return {
        "source_types": source_types,
        "modalities": modalities,
        "projects": projects,
        "sources": [
            {"id": source.id, "title": source.title, "source_type": source.source_type}
            for source in sources
        ],
    }
