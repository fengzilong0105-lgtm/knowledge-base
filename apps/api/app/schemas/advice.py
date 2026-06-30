from typing import Literal

from pydantic import BaseModel, Field


class ActionItem(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    description: str = Field(min_length=1, max_length=4000)
    priority: Literal["high", "medium", "low"] = "medium"


class RiskItem(BaseModel):
    description: str = Field(min_length=1, max_length=2000)
    severity: Literal["high", "medium", "low"] = "medium"
    mitigation: str | None = Field(default=None, max_length=2000)


class EvidenceCitation(BaseModel):
    evidence_index: int = Field(ge=1, le=50)
    quote: str | None = Field(default=None, max_length=2000)
    relevance: str = Field(min_length=1, max_length=2000)


class AdviceStructuredOutput(BaseModel):
    conclusion: str = Field(min_length=1, max_length=4000)
    summary: str = Field(min_length=1, max_length=4000)
    rationale: list[str] = Field(min_length=1)
    action_items: list[ActionItem] = Field(default_factory=list)
    risks: list[RiskItem] = Field(default_factory=list)
    evidence_citations: list[EvidenceCitation] = Field(default_factory=list)


class AdviceGenerateRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    source_id: int | None = None
    evidence_limit: int | None = Field(default=None, ge=1, le=20)
    use_rerank: bool | None = None
    use_hybrid: bool | None = None
    use_dedup: bool | None = None
    save: bool = True


class AdviceEvidenceItem(BaseModel):
    citation_index: int
    chunk_id: int
    document_id: int
    source_id: int
    score: float
    vector_score: float | None = None
    rerank_score: float | None = None
    content: str
    title: str
    source_type: str
    file_path: str | None
    chunk_metadata: dict
    cited: bool = False


class AdviceReportMetadata(BaseModel):
    llm_provider: str
    llm_model: str
    rerank_applied: bool
    evidence_count: int
    generation_attempts: int
    degraded: bool = False
    structured: AdviceStructuredOutput | None = None


class AdviceReportResponse(BaseModel):
    id: int | None = None
    query: str
    content: str
    evidence: list[AdviceEvidenceItem]
    report_metadata: AdviceReportMetadata
    created_at: str | None = None


class AdviceReportListItem(BaseModel):
    id: int
    query: str
    summary: str
    evidence_count: int
    llm_provider: str
    llm_model: str
    degraded: bool
    created_at: str


class PaginatedAdviceReports(BaseModel):
    items: list[AdviceReportListItem]
    total: int
