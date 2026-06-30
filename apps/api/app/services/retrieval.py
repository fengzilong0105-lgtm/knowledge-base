from __future__ import annotations

from kb_shared.config import get_settings
from kb_shared.dedup import deduplicate_items
from kb_shared.embedding import get_embedding_service
from kb_shared.hybrid import reciprocal_rank_fusion, score_keyword
from kb_shared.rerank import get_rerank_service
from kb_shared.search_filters import SearchFilters
from kb_shared.vectorstore import get_qdrant_store
from sqlalchemy.orm import Session

from app.db.models.chunk import Chunk
from app.db.models.document import Document
from app.db.models.knowledge_source import KnowledgeSource
from app.schemas.search import SearchHit
from app.services.keyword_search import keyword_search_chunks


def build_search_filters(
    *,
    source_id: int | None = None,
    filters: SearchFilters | None = None,
) -> SearchFilters:
    effective = filters or SearchFilters()
    if source_id is not None and effective.source_id is None:
        effective.source_id = source_id
    return effective


def _resolve_match_reason(
    *,
    vector_score: float | None,
    keyword_score: float | None,
    hybrid_applied: bool,
) -> str:
    if hybrid_applied and vector_score is not None and keyword_score is not None:
        if vector_score > 0 and keyword_score > 0:
            return "hybrid"
        if keyword_score > 0:
            return "keyword"
        return "vector"
    if keyword_score and keyword_score > 0 and not vector_score:
        return "keyword"
    return "vector"


def _build_hit_from_chunk(
    db: Session,
    chunk: Chunk,
    *,
    score: float,
    vector_score: float | None = None,
    keyword_score: float | None = None,
    hybrid_score: float | None = None,
    rerank_score: float | None = None,
    match_reason: str | None = None,
    payload_data: dict | None = None,
) -> SearchHit:
    payload_data = payload_data or {}
    document = db.get(Document, chunk.document_id)
    source = db.get(KnowledgeSource, document.source_id) if document else None

    return SearchHit(
        chunk_id=chunk.id,
        document_id=chunk.document_id,
        source_id=source.id if source else int(payload_data.get("source_id", 0)),
        score=score,
        vector_score=vector_score,
        keyword_score=keyword_score,
        rerank_score=rerank_score,
        hybrid_score=hybrid_score,
        match_reason=match_reason,
        content=chunk.content,
        title=document.title if document else str(payload_data.get("document_title", "")),
        source_type=source.source_type if source else str(payload_data.get("source_type", "")),
        file_path=document.file_path if document else payload_data.get("file_path"),
        chunk_metadata=chunk.chunk_metadata,
    )


def retrieve_evidence(
    db: Session,
    query: str,
    *,
    limit: int = 10,
    source_id: int | None = None,
    filters: SearchFilters | None = None,
    use_rerank: bool | None = None,
    use_hybrid: bool | None = None,
    use_dedup: bool | None = None,
    deny_all: bool = False,
) -> tuple[list[SearchHit], dict]:
    """Retrieve top-k evidence: filters -> dense/hybrid -> rerank -> dedup."""
    settings = get_settings()
    effective_filters = build_search_filters(source_id=source_id, filters=filters)
    meta = {
        "rerank_applied": False,
        "hybrid_applied": False,
        "dedup_applied": False,
        "filters_applied": effective_filters.to_public_dict(),
        "total_candidates": 0,
        "dedup_removed": 0,
    }
    if deny_all:
        return [], meta

    embedding = get_embedding_service()
    vectorstore = get_qdrant_store()
    rerank = get_rerank_service()
    should_rerank = use_rerank if use_rerank is not None else rerank.enabled
    should_hybrid = use_hybrid if use_hybrid is not None else settings.hybrid_search_enabled
    should_dedup = use_dedup if use_dedup is not None else settings.search_dedup_enabled

    retrieve_limit = limit
    if should_rerank or should_hybrid or should_dedup:
        retrieve_limit = min(
            limit * max(1, settings.search_candidates_multiplier),
            100,
        )

    query_vector = embedding.embed_query(query)
    meta.update(
        {
            "rerank_applied": False,
            "hybrid_applied": False,
            "dedup_applied": False,
            "filters_applied": effective_filters.to_public_dict(),
            "total_candidates": 0,
            "dedup_removed": 0,
        }
    )

    try:
        vectorstore.ensure_collection(embedding.dimension)
        dense_results = vectorstore.search(
            query_vector,
            limit=retrieve_limit,
            filters=effective_filters,
        )
    except Exception as exc:
        message = str(exc).lower()
        if "doesn't exist" in message or "not found" in message:
            return [], meta
        raise

    dense_ranked_ids: list[int] = []
    dense_scores: dict[int, float] = {}
    payload_by_chunk: dict[int, dict] = {}
    for result in dense_results:
        payload_data = result.payload or {}
        chunk_id = payload_data.get("chunk_id")
        if chunk_id is None:
            continue
        chunk_id_int = int(chunk_id)
        dense_ranked_ids.append(chunk_id_int)
        dense_scores[chunk_id_int] = float(result.score or 0)
        payload_by_chunk[chunk_id_int] = payload_data

    keyword_scores: dict[int, float] = {}
    keyword_ranked_ids: list[int] = []
    if should_hybrid:
        keyword_rows = keyword_search_chunks(
            db,
            query,
            filters=effective_filters,
            limit=settings.hybrid_keyword_limit,
        )
        keyword_ranked_ids = [chunk_id for chunk_id, _score in keyword_rows]
        keyword_scores = {chunk_id: score for chunk_id, score in keyword_rows}
        meta["hybrid_applied"] = bool(keyword_ranked_ids)

    if should_hybrid and keyword_ranked_ids:
        fused = reciprocal_rank_fusion(dense_ranked_ids, keyword_ranked_ids)
        ordered_chunk_ids = [chunk_id for chunk_id, _score in fused]
    else:
        ordered_chunk_ids = dense_ranked_ids

    meta["total_candidates"] = len(ordered_chunk_ids)
    candidates: list[SearchHit] = []
    for chunk_id in ordered_chunk_ids:
        chunk = db.get(Chunk, chunk_id)
        if not chunk:
            continue

        vector_score = dense_scores.get(chunk_id)
        keyword_score = keyword_scores.get(chunk_id)
        if keyword_score is None and should_hybrid:
            computed = score_keyword(query, chunk.content)
            keyword_score = computed if computed > 0 else None

        hybrid_score = None
        if meta["hybrid_applied"]:
            hybrid_score = (vector_score or 0.0) * 0.6 + (keyword_score or 0.0) * 0.4
            if vector_score is None and keyword_score is not None:
                hybrid_score = keyword_score
            score = hybrid_score if hybrid_score is not None else (vector_score or 0.0)
        else:
            score = vector_score or 0.0

        candidates.append(
            _build_hit_from_chunk(
                db,
                chunk,
                score=score,
                vector_score=vector_score,
                keyword_score=keyword_score,
                hybrid_score=hybrid_score,
                match_reason=_resolve_match_reason(
                    vector_score=vector_score,
                    keyword_score=keyword_score,
                    hybrid_applied=meta["hybrid_applied"],
                ),
                payload_data=payload_by_chunk.get(chunk_id),
            )
        )

    candidates.sort(key=lambda item: item.score, reverse=True)

    if should_rerank and len(candidates) > 1:
        rerank_scores = rerank.rerank(query, [hit.content for hit in candidates])
        for hit, rerank_score in zip(candidates, rerank_scores, strict=True):
            hit.rerank_score = rerank_score
            hit.score = rerank_score
        candidates.sort(key=lambda item: item.score, reverse=True)
        meta["rerank_applied"] = True

    if should_dedup and candidates:
        candidates, removed = deduplicate_items(
            candidates,
            max_per_document=settings.search_max_per_document,
            max_per_source=settings.search_max_per_source,
            get_document_id=lambda hit: hit.document_id,
            get_source_id=lambda hit: hit.source_id,
            get_content=lambda hit: hit.content,
            get_score=lambda hit: hit.score,
        )
        meta["dedup_applied"] = True
        meta["dedup_removed"] = removed

    return candidates[:limit], meta
