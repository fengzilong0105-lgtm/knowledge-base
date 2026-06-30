from __future__ import annotations

import json
from pathlib import Path

from kb_shared.config import get_settings
from kb_shared.search_filters import SearchFilters
from sqlalchemy.orm import Session

from app.schemas.search import (
    RetrievalEvalCase,
    RetrievalEvalCaseResult,
    RetrievalEvalRequest,
    RetrievalEvalResponse,
    SearchRequest,
    SearchResponse,
)
from app.services import retrieval
from app.services.keyword_search import list_search_filter_options
from app.services.policy import AccessContext, allowed_source_ids, apply_search_policy, list_readable_project_ids


def _filters_from_request(payload: SearchRequest) -> SearchFilters:
    data = payload.filters.model_dump(exclude_none=True) if payload.filters else {}
    if payload.source_id is not None:
        data["source_id"] = payload.source_id
    return SearchFilters(**data)


def search_knowledge(db: Session, ctx: AccessContext, payload: SearchRequest) -> SearchResponse:
    user_filters = _filters_from_request(payload)
    effective_filters, deny_all = apply_search_policy(db, ctx, user_filters)
    hits, meta = retrieval.retrieve_evidence(
        db,
        payload.query,
        limit=payload.limit,
        filters=effective_filters,
        use_rerank=payload.use_rerank,
        use_hybrid=payload.use_hybrid,
        use_dedup=payload.use_dedup,
        deny_all=deny_all,
    )
    return SearchResponse(
        query=payload.query,
        hits=hits,
        rerank_applied=meta["rerank_applied"],
        hybrid_applied=meta["hybrid_applied"],
        dedup_applied=meta["dedup_applied"],
        filters_applied=meta["filters_applied"],
        total_candidates=meta["total_candidates"],
        dedup_removed=meta["dedup_removed"],
    )


def get_search_options(db: Session, ctx: AccessContext) -> dict:
    readable_projects = list_readable_project_ids(ctx)
    readable_sources = allowed_source_ids(db, ctx)
    return list_search_filter_options(
        db,
        readable_project_ids=readable_projects,
        readable_source_ids=readable_sources,
    )


def _default_eval_cases() -> list[RetrievalEvalCase]:
    settings = get_settings()
    eval_path = settings.project_root / "data" / "eval" / "retrieval-eval.json"
    if not eval_path.exists():
        return []
    data = json.loads(eval_path.read_text(encoding="utf-8"))
    raw_cases = data.get("cases") if isinstance(data, dict) else data
    if not isinstance(raw_cases, list):
        return []
    return [RetrievalEvalCase.model_validate(item) for item in raw_cases]


def run_retrieval_eval(
    db: Session,
    ctx: AccessContext,
    payload: RetrievalEvalRequest,
) -> RetrievalEvalResponse:
    cases = payload.cases or _default_eval_cases()
    if not cases:
        return RetrievalEvalResponse(total_cases=0, passed_cases=0, pass_rate=0.0, results=[])

    _, deny_all = apply_search_policy(db, ctx, SearchFilters())
    results: list[RetrievalEvalCaseResult] = []
    passed = 0

    for case in cases:
        hits, _meta = retrieval.retrieve_evidence(
            db,
            case.query,
            limit=payload.limit,
            use_rerank=payload.use_rerank,
            use_hybrid=payload.use_hybrid,
            use_dedup=payload.use_dedup,
            deny_all=deny_all,
        )
        matched_source_ids = sorted({hit.source_id for hit in hits})
        content_blob = "\n".join(hit.content for hit in hits).lower()
        matched_keywords = [
            keyword for keyword in case.expected_keywords if keyword.lower() in content_blob
        ]

        source_ok = True
        if case.expected_source_ids:
            source_ok = any(source_id in matched_source_ids for source_id in case.expected_source_ids)

        keyword_ok = True
        if case.expected_keywords:
            keyword_ok = len(matched_keywords) >= max(1, len(case.expected_keywords) // 2)

        case_passed = len(hits) >= case.min_hits and source_ok and keyword_ok
        if case_passed:
            passed += 1

        results.append(
            RetrievalEvalCaseResult(
                case_id=case.id,
                query=case.query,
                hit_count=len(hits),
                passed=case_passed,
                matched_source_ids=matched_source_ids,
                matched_keywords=matched_keywords,
                top_titles=[hit.title for hit in hits[:3]],
            )
        )

    total = len(cases)
    return RetrievalEvalResponse(
        total_cases=total,
        passed_cases=passed,
        pass_rate=round(passed / total, 4) if total else 0.0,
        results=results,
    )
