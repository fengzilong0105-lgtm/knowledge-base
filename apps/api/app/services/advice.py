from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator

from fastapi import HTTPException
from kb_shared.config import get_settings
from kb_shared.llm import LLMError, parse_json_response, prefers_plain_json_prompt
from kb_shared.search_filters import SearchFilters
from pydantic import ValidationError
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.db.models.advice_report import AdviceReport
from app.db.models.knowledge_source import KnowledgeSource
from app.schemas.advice import (
    AdviceEvidenceItem,
    AdviceGenerateRequest,
    AdviceReportListItem,
    AdviceReportMetadata,
    AdviceReportResponse,
    AdviceStructuredOutput,
    EvidenceCitation,
    PaginatedAdviceReports,
)
from app.schemas.search import SearchHit
from app.services.llm_factory import get_llm_service
from app.services.policy import (
    AccessContext,
    apply_search_policy,
    list_readable_project_ids,
)
from app.db.session import SessionLocal
from app.services import audit_service
from kb_shared.enums import AuditAction, AuditResourceType, ProjectRole, WorkspaceRole

from app.services.retrieval import retrieve_evidence

logger = logging.getLogger(__name__)

_PROJECT_ADMIN_ROLES = {
    ProjectRole.PROJECT_OWNER.value,
    ProjectRole.PROJECT_ADMIN.value,
}


def _is_workspace_admin(role: str | None) -> bool:
    return role in {WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value}


def _admin_project_ids(ctx: AccessContext) -> set[int]:
    if _is_workspace_admin(ctx.workspace_role):
        return set(ctx.project_roles.keys())
    return {
        project_id
        for project_id, role in ctx.project_roles.items()
        if role in _PROJECT_ADMIN_ROLES
    }


def _can_read_report(ctx: AccessContext, report: AdviceReport) -> bool:
    if ctx.auth_bypass:
        return True

    visibility = report.visibility or "private"
    if visibility == "workspace":
        return _is_workspace_admin(ctx.workspace_role)
    if visibility == "project":
        return report.project_id in ctx.project_roles
    if report.created_by_user_id is not None and report.created_by_user_id == ctx.user_id:
        return True
    return report.project_id in _admin_project_ids(ctx)


def _can_delete_report(ctx: AccessContext, report: AdviceReport) -> bool:
    if ctx.auth_bypass:
        return True
    if report.created_by_user_id is not None and report.created_by_user_id == ctx.user_id:
        return True
    return report.project_id in _admin_project_ids(ctx)


def _report_visibility_filter(ctx: AccessContext):
    if ctx.auth_bypass:
        return None

    readable = list_readable_project_ids(ctx)
    if not readable:
        return AdviceReport.id == -1

    admin_projects = _admin_project_ids(ctx)
    clauses = [
        and_(AdviceReport.visibility == "project", AdviceReport.project_id.in_(readable)),
        and_(
            AdviceReport.visibility == "private",
            AdviceReport.created_by_user_id == ctx.user_id,
        ),
    ]
    if admin_projects:
        clauses.append(
            and_(
                AdviceReport.visibility == "private",
                AdviceReport.project_id.in_(admin_projects),
            )
        )
    if _is_workspace_admin(ctx.workspace_role):
        clauses.append(AdviceReport.visibility == "workspace")
    return or_(*clauses)


def _resolve_report_project_id(
    db: Session,
    ctx: AccessContext,
    *,
    payload_source_id: int | None,
    effective_filters: SearchFilters,
    hits: list[SearchHit],
) -> int:
    if effective_filters.project_ids and len(effective_filters.project_ids) == 1:
        return effective_filters.project_ids[0]

    if payload_source_id is not None:
        source = db.get(KnowledgeSource, payload_source_id)
        if source is not None:
            return source.project_id

    if hits:
        source = db.get(KnowledgeSource, hits[0].source_id)
        if source is not None:
            return source.project_id

    from app.services.org_bootstrap import ensure_default_org

    _, default_project = ensure_default_org(db)
    return default_project.id

ADVICE_SYSTEM_PROMPT = """你是一名严谨的知识库顾问。你只能基于用户提供的证据片段回答问题，不得编造知识库中不存在的事实。

输出必须是合法 JSON，且严格符合以下 schema：
{
  "conclusion": "一句话核心结论",
  "summary": "2-4 句摘要，说明问题背景与建议方向",
  "rationale": ["依据要点1", "依据要点2"],
  "action_items": [
    {"title": "行动标题", "description": "具体做法", "priority": "high|medium|low"}
  ],
  "risks": [
    {"description": "风险描述", "severity": "high|medium|low", "mitigation": "缓解措施或 null"}
  ],
  "evidence_citations": [
    {"evidence_index": 1, "quote": "可选原文摘录", "relevance": "该证据如何支撑结论"}
  ]
}

规则：
1. conclusion、summary、rationale 必须全部来自证据，证据不足时明确说明不足。
2. evidence_citations 中的 evidence_index 必须对应用户消息里 [E1]、[E2] 等编号。
3. 每条结论性陈述至少引用一条 evidence_citations。
4. action_items 要可执行；risks 要具体；没有风险时 risks 可为空数组。
5. 只输出 JSON，不要 Markdown 代码块，不要额外解释。
6. JSON 总长度控制在 2000 字符以内；rationale 最多 3 条，action_items 最多 4 条，quote 摘录尽量短。"""

ADVICE_STREAM_MARKDOWN_PROMPT = """你是一名严谨的知识库顾问。你只能基于用户提供的证据片段回答问题，不得编造知识库中不存在的事实。

请直接输出 Markdown 格式建议报告（不要用 ``` 代码块包裹），必须包含以下章节：

# 知识库建议报告

## 核心结论

## 摘要

## 依据

## 行动项

## 风险

## 证据引用

规则：
1. conclusion、summary、rationale 必须全部来自证据，证据不足时在结论中明确说明。
2. 证据引用必须使用用户消息里的 [E1]、[E2] 等编号。
3. 行动项要可执行；风险要具体；没有风险时在「风险」章节写 _未识别到显著风险_。
4. 全文使用中文，不要输出英文。
5. 不要输出思考过程、推理说明或任何报告正文以外的文字；第一行必须是「# 知识库建议报告」。
6. 只输出 Markdown，不要 JSON，不要额外解释。"""

REPORT_START_MARKERS = ("# 知识库建议报告", "## 核心结论")


def _format_evidence_block(hits: list[SearchHit], *, max_chars: int = 600) -> str:
    blocks: list[str] = []
    for index, hit in enumerate(hits, start=1):
        source_ref = hit.file_path or hit.chunk_metadata.get("url") or f"source #{hit.source_id}"
        meta_parts: list[str] = [
            f"类型: {hit.source_type}",
            f"标题: {hit.title}",
            f"来源: {source_ref}",
        ]
        if hit.chunk_metadata.get("symbol_name"):
            meta_parts.append(f"符号: {hit.chunk_metadata['symbol_name']}")
        if hit.chunk_metadata.get("start_line") is not None:
            meta_parts.append(
                f"行号: {hit.chunk_metadata.get('start_line')}-{hit.chunk_metadata.get('end_line')}"
            )
        content = hit.content
        if len(content) > max_chars:
            content = content[:max_chars] + "…"
        blocks.append(f"[E{index}] ({', '.join(meta_parts)})\n{content}")
    return "\n\n".join(blocks)


def _build_user_prompt(query: str, hits: list[SearchHit], *, stream: bool = False) -> str:
    output_hint = (
        "请基于以上证据生成 Markdown 建议报告，第一行必须是「# 知识库建议报告」。"
        if stream
        else "请基于以上证据生成结构化建议 JSON。"
    )
    if not hits:
        if stream:
            return (
                f"用户问题：{query}\n\n"
                "当前知识库未检索到相关证据。请输出 Markdown 报告，在「核心结论」和「摘要」中说明证据不足，"
                "「依据」说明需要补充哪些资料，「行动项」给出补充知识库的建议。"
                "第一行必须是「# 知识库建议报告」。"
            )
        return (
            f"用户问题：{query}\n\n"
            "当前知识库未检索到相关证据。请输出 JSON，在 conclusion 和 summary 中说明证据不足，"
            "rationale 说明需要补充哪些资料，action_items 给出补充知识库的建议，"
            "evidence_citations 可为空数组。"
        )
    evidence_block = _format_evidence_block(hits)
    return (
        f"用户问题：{query}\n\n"
        f"可用证据（共 {len(hits)} 条）：\n\n"
        f"{evidence_block}\n\n"
        f"{output_hint}"
    )


def _priority_label(priority: str) -> str:
    return {"high": "高", "medium": "中", "low": "低"}.get(priority, priority)


def _severity_label(severity: str) -> str:
    return {"high": "高", "medium": "中", "low": "低"}.get(severity, severity)


def structured_to_markdown(
    query: str,
    structured: AdviceStructuredOutput,
    evidence: list[AdviceEvidenceItem],
) -> str:
    lines = [
        "# 知识库建议报告",
        "",
        f"**问题**：{query}",
        "",
        "## 核心结论",
        "",
        structured.conclusion,
        "",
        "## 摘要",
        "",
        structured.summary,
        "",
        "## 依据",
        "",
    ]
    for index, item in enumerate(structured.rationale, start=1):
        lines.append(f"{index}. {item}")
    lines.extend(["", "## 行动项", ""])
    if structured.action_items:
        for index, item in enumerate(structured.action_items, start=1):
            lines.append(
                f"{index}. **{item.title}**（优先级：{_priority_label(item.priority)}）\n"
                f"   {item.description}"
            )
    else:
        lines.append("_暂无具体行动项_")

    lines.extend(["", "## 风险", ""])
    if structured.risks:
        for index, item in enumerate(structured.risks, start=1):
            mitigation = item.mitigation or "待补充"
            lines.append(
                f"{index}. **{_severity_label(item.severity)}**：{item.description}\n"
                f"   - 缓解措施：{mitigation}"
            )
    else:
        lines.append("_未识别到显著风险_")

    lines.extend(["", "## 证据引用", ""])
    cited_indices = {item.evidence_index for item in structured.evidence_citations}
    evidence_map = {item.citation_index: item for item in evidence}
    for citation in structured.evidence_citations:
        ref = evidence_map.get(citation.evidence_index)
        title = ref.title if ref else f"证据 #{citation.evidence_index}"
        lines.append(f"### [E{citation.evidence_index}] {title}")
        lines.append("")
        lines.append(f"- **相关性**：{citation.relevance}")
        if citation.quote:
            lines.append(f"- **摘录**：> {citation.quote}")
        if ref:
            source = ref.file_path or str(
                ref.chunk_metadata.get("url") or f"source #{ref.source_id}"
            )
            lines.append(f"- **来源**：{source}")
        lines.append("")

    uncited = [item for item in evidence if item.citation_index not in cited_indices]
    if uncited:
        lines.extend(["## 其他检索证据", ""])
        for item in uncited:
            lines.append(f"- [E{item.citation_index}] {item.title}（score {item.score:.4f}）")

    return "\n".join(lines).strip() + "\n"


def _hits_to_evidence(
    hits: list[SearchHit],
    cited_indices: set[int] | None = None,
) -> list[AdviceEvidenceItem]:
    cited = cited_indices or set()
    return [
        AdviceEvidenceItem(
            citation_index=index,
            chunk_id=hit.chunk_id,
            document_id=hit.document_id,
            source_id=hit.source_id,
            score=hit.score,
            vector_score=hit.vector_score,
            rerank_score=hit.rerank_score,
            content=hit.content,
            title=hit.title,
            source_type=hit.source_type,
            file_path=hit.file_path,
            chunk_metadata=hit.chunk_metadata,
            cited=index in cited,
        )
        for index, hit in enumerate(hits, start=1)
    ]


def _advice_max_tokens(model: str, settings_max: int) -> int:
    if prefers_plain_json_prompt(model):
        return min(4096, settings_max)
    return min(2048, settings_max)


def _generate_structured(
    query: str,
    hits: list[SearchHit],
) -> tuple[AdviceStructuredOutput, int, bool]:
    settings = get_settings()
    llm = get_llm_service()
    messages = [
        {"role": "system", "content": ADVICE_SYSTEM_PROMPT},
        {"role": "user", "content": _build_user_prompt(query, hits)},
    ]

    last_error: str | None = None
    max_attempts = max(1, settings.advice_max_retries + 1)
    token_budget = _advice_max_tokens(llm.model, settings.llm_max_tokens)
    use_native_json_mode = not prefers_plain_json_prompt(llm.model)

    for attempt in range(1, max_attempts + 1):
        try:
            raw = llm.chat(
                messages,
                json_mode=use_native_json_mode,
                max_tokens=token_budget,
                temperature=0.2 if attempt > 1 else None,
            )
            data = parse_json_response(raw)
            structured = AdviceStructuredOutput.model_validate(data)
            return structured, attempt, False
        except (LLMError, ValidationError) as exc:
            last_error = str(exc)
            logger.warning("Advice generation attempt %s failed: %s", attempt, exc)
            if attempt < max_attempts:
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "上次输出无效。请重新输出一个更短、完整的 JSON 对象，"
                            "不要换行符嵌入未转义字符串，rationale 最多 2 条，"
                            "action_items 最多 2 条，确保 JSON 可被 json.loads 解析。"
                            f"错误：{exc}"
                        ),
                    }
                )
                use_native_json_mode = False

    degraded_structured = AdviceStructuredOutput(
        conclusion="模型未能生成结构化建议，已降级输出。",
        summary=last_error or "结构化解析失败，请检查 LLM 服务配置。",
        rationale=["请确认 Ollama/OpenAI 已启动且模型可用，然后重试。"],
        action_items=[],
        risks=[],
        evidence_citations=[
            EvidenceCitation(
                evidence_index=1,
                quote=None,
                relevance="降级模式：无法自动完成证据关联",
            )
        ]
        if hits
        else [EvidenceCitation(evidence_index=1, quote=None, relevance="无可用证据")],
    )
    return degraded_structured, max_attempts, True


def _format_sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _strip_report_preamble(text: str) -> str:
    for marker in REPORT_START_MARKERS:
        idx = text.find(marker)
        if idx >= 0:
            return text[idx:].lstrip()
    return text.strip()


class _AdviceStreamFilter:
    """Drop model preamble/thinking until the report heading appears."""

    _MAX_HOLD = 512

    def __init__(self) -> None:
        self._hold = ""
        self._started = False
        self._clean = ""

    def feed(self, delta: str) -> str:
        if self._started:
            self._clean += delta
            return delta

        self._hold += delta
        for marker in REPORT_START_MARKERS:
            idx = self._hold.find(marker)
            if idx >= 0:
                self._started = True
                chunk = self._hold[idx:]
                self._hold = ""
                self._clean = chunk
                return chunk

        if len(self._hold) > self._MAX_HOLD:
            self._hold = self._hold[-self._MAX_HOLD :]
        return ""

    @property
    def cleaned(self) -> str:
        if self._clean:
            return self._clean.strip()
        return _strip_report_preamble(self._hold)


def _split_markdown_sections(markdown: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    current_key = ""
    current_lines: list[str] = []
    for line in markdown.splitlines():
        if line.startswith("## "):
            if current_key:
                sections[current_key] = "\n".join(current_lines).strip()
            current_key = line[3:].strip()
            current_lines = []
        elif current_key:
            current_lines.append(line)
    if current_key:
        sections[current_key] = "\n".join(current_lines).strip()
    return sections


def _parse_numbered_lines(text: str) -> list[str]:
    items: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("_"):
            continue
        matched = re.match(r"^\d+\.\s*(.+)$", stripped)
        if matched:
            items.append(matched.group(1).strip())
    return items


def _parse_evidence_citations(section_text: str) -> list[EvidenceCitation]:
    citations: list[EvidenceCitation] = []
    blocks = re.split(r"###\s*\[E(\d+)\]", section_text)
    if len(blocks) <= 1:
        return citations

    index = 1
    while index < len(blocks) - 1:
        evidence_index = int(blocks[index])
        body = blocks[index + 1]
        relevance_match = re.search(r"\*\*相关性\*\*：(.+)", body)
        quote_match = re.search(r"\*\*摘录\*\*：>\s*(.+)", body)
        relevance = relevance_match.group(1).strip() if relevance_match else "见报告正文"
        quote = quote_match.group(1).strip() if quote_match else None
        citations.append(
            EvidenceCitation(
                evidence_index=evidence_index,
                quote=quote,
                relevance=relevance,
            )
        )
        index += 2
    return citations


def _markdown_to_structured(
    markdown: str,
    hits: list[SearchHit],
) -> tuple[AdviceStructuredOutput, bool]:
    cleaned = _strip_report_preamble(markdown.strip())
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()

    sections = _split_markdown_sections(cleaned)
    conclusion = sections.get("核心结论", "").strip() or "（未能解析结论）"
    summary = sections.get("摘要", "").strip() or conclusion
    rationale = _parse_numbered_lines(sections.get("依据", "")) or [summary]
    evidence_citations = _parse_evidence_citations(sections.get("证据引用", ""))
    if not evidence_citations and hits:
        evidence_citations = [
            EvidenceCitation(
                evidence_index=1,
                quote=None,
                relevance="见报告正文中的证据引用章节",
            )
        ]

    structured = AdviceStructuredOutput(
        conclusion=conclusion,
        summary=summary,
        rationale=rationale,
        action_items=[],
        risks=[],
        evidence_citations=evidence_citations,
    )
    return structured, False


def _persist_advice_report(
    db: Session,
    ctx: AccessContext,
    *,
    payload: AdviceGenerateRequest,
    effective_filters: SearchFilters,
    hits: list[SearchHit],
    markdown: str,
    evidence: list[AdviceEvidenceItem],
    metadata: AdviceReportMetadata,
    structured: AdviceStructuredOutput,
) -> AdviceReport:
    project_id = _resolve_report_project_id(
        db,
        ctx,
        payload_source_id=payload.source_id,
        effective_filters=effective_filters,
        hits=hits,
    )
    report = AdviceReport(
        project_id=project_id,
        created_by_user_id=None if ctx.auth_bypass else ctx.user_id,
        visibility="private",
        query=payload.query,
        content=markdown,
        evidence=[item.model_dump() for item in evidence],
        report_metadata={
            **metadata.model_dump(),
            "structured": structured.model_dump(),
            "source_id": payload.source_id,
        },
    )
    db.add(report)
    db.flush()
    audit_service.log(
        db,
        ctx,
        AuditAction.REPORT_CREATE,
        AuditResourceType.REPORT,
        resource_id=report.id,
        detail={
            "query": payload.query,
            "project_id": project_id,
            "evidence_count": len(evidence),
        },
    )
    db.commit()
    db.refresh(report)
    return report


def _stream_advice_events(
    db: Session,
    ctx: AccessContext,
    payload: AdviceGenerateRequest,
) -> Iterator[str]:
    settings = get_settings()
    evidence_limit = payload.evidence_limit or settings.advice_evidence_limit
    user_filters = SearchFilters(source_id=payload.source_id) if payload.source_id is not None else SearchFilters()
    effective_filters, deny_all = apply_search_policy(db, ctx, user_filters)

    yield _format_sse("status", {"phase": "retrieving"})

    hits, meta = retrieve_evidence(
        db,
        payload.query,
        limit=evidence_limit,
        filters=effective_filters,
        use_rerank=payload.use_rerank,
        use_hybrid=payload.use_hybrid,
        use_dedup=payload.use_dedup,
        deny_all=deny_all,
    )
    rerank_applied = meta["rerank_applied"]
    evidence = _hits_to_evidence(hits)
    yield _format_sse(
        "evidence",
        {
            "evidence": [item.model_dump() for item in evidence],
            "rerank_applied": rerank_applied,
        },
    )

    yield _format_sse("status", {"phase": "generating"})

    llm = get_llm_service()
    messages = [
        {"role": "system", "content": ADVICE_STREAM_MARKDOWN_PROMPT},
        {"role": "user", "content": _build_user_prompt(payload.query, hits, stream=True)},
    ]
    token_budget = _advice_max_tokens(llm.model, settings.llm_max_tokens)

    stream_filter = _AdviceStreamFilter()
    for delta in llm.chat_stream(messages, max_tokens=token_budget):
        visible = stream_filter.feed(delta)
        if visible:
            yield _format_sse("delta", {"content": visible})

    markdown = stream_filter.cleaned
    if not markdown:
        raise LLMError("模型返回为空")

    structured, degraded = _markdown_to_structured(markdown, hits)
    cited_indices = {item.evidence_index for item in structured.evidence_citations}
    evidence = _hits_to_evidence(hits, cited_indices)

    metadata = AdviceReportMetadata(
        llm_provider=llm.provider,
        llm_model=llm.model,
        rerank_applied=rerank_applied,
        evidence_count=len(evidence),
        generation_attempts=1,
        degraded=degraded,
        structured=structured,
    )

    report_id: int | None = None
    created_at: str | None = None
    if payload.save:
        report = _persist_advice_report(
            db,
            ctx,
            payload=payload,
            effective_filters=effective_filters,
            hits=hits,
            markdown=markdown,
            evidence=evidence,
            metadata=metadata,
            structured=structured,
        )
        report_id = report.id
        created_at = report.created_at.isoformat() if report.created_at else None

    response = AdviceReportResponse(
        id=report_id,
        query=payload.query,
        content=markdown,
        evidence=evidence,
        report_metadata=metadata,
        created_at=created_at,
    )
    yield _format_sse("done", response.model_dump())


def iter_advice_stream(
    ctx: AccessContext,
    payload: AdviceGenerateRequest,
) -> Iterator[str]:
    db = SessionLocal()
    try:
        yield from _stream_advice_events(db, ctx, payload)
    except LLMError as exc:
        yield _format_sse("error", {"message": str(exc)})
    except Exception as exc:
        logger.exception("Advice stream failed")
        yield _format_sse("error", {"message": str(exc)})
    finally:
        db.close()


def _report_to_response(report: AdviceReport) -> AdviceReportResponse:
    metadata_raw = report.report_metadata or {}
    structured_data = metadata_raw.get("structured")
    structured = (
        AdviceStructuredOutput.model_validate(structured_data)
        if structured_data
        else None
    )
    metadata = AdviceReportMetadata(
        llm_provider=str(metadata_raw.get("llm_provider", "")),
        llm_model=str(metadata_raw.get("llm_model", "")),
        rerank_applied=bool(metadata_raw.get("rerank_applied", False)),
        evidence_count=int(metadata_raw.get("evidence_count", len(report.evidence or []))),
        generation_attempts=int(metadata_raw.get("generation_attempts", 1)),
        degraded=bool(metadata_raw.get("degraded", False)),
        structured=structured,
    )
    evidence = [AdviceEvidenceItem.model_validate(item) for item in (report.evidence or [])]
    return AdviceReportResponse(
        id=report.id,
        query=report.query,
        content=report.content,
        evidence=evidence,
        report_metadata=metadata,
        created_at=report.created_at.isoformat() if report.created_at else None,
    )


def generate_advice(
    db: Session,
    ctx: AccessContext,
    payload: AdviceGenerateRequest,
) -> AdviceReportResponse:
    settings = get_settings()
    evidence_limit = payload.evidence_limit or settings.advice_evidence_limit
    user_filters = SearchFilters(source_id=payload.source_id) if payload.source_id is not None else SearchFilters()
    effective_filters, deny_all = apply_search_policy(db, ctx, user_filters)

    try:
        hits, meta = retrieve_evidence(
            db,
            payload.query,
            limit=evidence_limit,
            filters=effective_filters,
            use_rerank=payload.use_rerank,
            use_hybrid=payload.use_hybrid,
            use_dedup=payload.use_dedup,
            deny_all=deny_all,
        )
        rerank_applied = meta["rerank_applied"]
        structured, attempts, degraded = _generate_structured(payload.query, hits)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    cited_indices = {item.evidence_index for item in structured.evidence_citations}
    evidence = _hits_to_evidence(hits, cited_indices)
    markdown = structured_to_markdown(payload.query, structured, evidence)

    llm = get_llm_service()
    metadata = AdviceReportMetadata(
        llm_provider=llm.provider,
        llm_model=llm.model,
        rerank_applied=rerank_applied,
        evidence_count=len(evidence),
        generation_attempts=attempts,
        degraded=degraded,
        structured=structured,
    )

    report_id: int | None = None
    created_at: str | None = None
    if payload.save:
        report = _persist_advice_report(
            db,
            ctx,
            payload=payload,
            effective_filters=effective_filters,
            hits=hits,
            markdown=markdown,
            evidence=evidence,
            metadata=metadata,
            structured=structured,
        )
        report_id = report.id
        created_at = report.created_at.isoformat() if report.created_at else None

    return AdviceReportResponse(
        id=report_id,
        query=payload.query,
        content=markdown,
        evidence=evidence,
        report_metadata=metadata,
        created_at=created_at,
    )


def list_advice_reports(
    db: Session,
    ctx: AccessContext,
    *,
    skip: int = 0,
    limit: int = 50,
) -> PaginatedAdviceReports:
    visibility_filter = _report_visibility_filter(ctx)
    base_query = select(AdviceReport)
    count_query = select(func.count()).select_from(AdviceReport)
    if visibility_filter is not None:
        base_query = base_query.where(visibility_filter)
        count_query = count_query.where(visibility_filter)

    total = db.scalar(count_query) or 0
    reports = db.scalars(
        base_query.order_by(AdviceReport.created_at.desc()).offset(skip).limit(limit)
    ).all()

    items: list[AdviceReportListItem] = []
    for report in reports:
        metadata = report.report_metadata or {}
        structured = metadata.get("structured") or {}
        summary = structured.get("summary") or report.content[:200]
        items.append(
            AdviceReportListItem(
                id=report.id,
                query=report.query,
                summary=summary,
                evidence_count=len(report.evidence or []),
                llm_provider=str(metadata.get("llm_provider", "")),
                llm_model=str(metadata.get("llm_model", "")),
                degraded=bool(metadata.get("degraded", False)),
                created_at=report.created_at.isoformat() if report.created_at else "",
            )
        )

    return PaginatedAdviceReports(items=items, total=total)


def get_advice_report(db: Session, ctx: AccessContext, report_id: int) -> AdviceReportResponse:
    report = db.get(AdviceReport, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if not _can_read_report(ctx, report):
        raise HTTPException(status_code=404, detail="Report not found")
    return _report_to_response(report)


def delete_advice_report(db: Session, ctx: AccessContext, report_id: int) -> None:
    report = db.get(AdviceReport, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if not _can_delete_report(ctx, report):
        raise HTTPException(status_code=403, detail="Cannot delete report")
    audit_service.log(
        db,
        ctx,
        AuditAction.REPORT_DELETE,
        AuditResourceType.REPORT,
        resource_id=report.id,
        detail={"query": report.query, "project_id": report.project_id},
    )
    db.delete(report)
    db.commit()
