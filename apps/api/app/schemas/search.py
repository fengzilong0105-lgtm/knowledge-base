from pydantic import BaseModel, Field


class SearchFiltersRequest(BaseModel):
    source_id: int | None = None
    source_ids: list[int] | None = None
    source_type: str | None = None
    source_types: list[str] | None = None
    modality: str | None = None
    modalities: list[str] | None = None
    document_id: int | None = None
    project: str | None = None


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=10, ge=1, le=50)
    source_id: int | None = None
    filters: SearchFiltersRequest | None = None
    use_rerank: bool | None = None
    use_hybrid: bool | None = None
    use_dedup: bool | None = None


class SearchHit(BaseModel):
    chunk_id: int
    document_id: int
    source_id: int
    score: float
    vector_score: float | None = None
    keyword_score: float | None = None
    rerank_score: float | None = None
    hybrid_score: float | None = None
    match_reason: str | None = None
    content: str
    title: str
    source_type: str
    file_path: str | None
    chunk_metadata: dict


class SearchResponse(BaseModel):
    query: str
    rerank_applied: bool = False
    hybrid_applied: bool = False
    dedup_applied: bool = False
    filters_applied: dict = Field(default_factory=dict)
    total_candidates: int = 0
    dedup_removed: int = 0
    hits: list[SearchHit]


class SearchOptionsResponse(BaseModel):
    source_types: list[str]
    modalities: list[str]
    projects: list[str]
    sources: list[dict[str, str | int]]


class RetrievalEvalCase(BaseModel):
    id: str
    query: str
    expected_source_ids: list[int] = Field(default_factory=list)
    expected_keywords: list[str] = Field(default_factory=list)
    min_hits: int = 1


class RetrievalEvalRequest(BaseModel):
    cases: list[RetrievalEvalCase] | None = None
    limit: int = Field(default=10, ge=1, le=50)
    use_hybrid: bool | None = None
    use_rerank: bool | None = None
    use_dedup: bool | None = None


class RetrievalEvalCaseResult(BaseModel):
    case_id: str
    query: str
    hit_count: int
    passed: bool
    matched_source_ids: list[int]
    matched_keywords: list[str]
    top_titles: list[str]


class RetrievalEvalResponse(BaseModel):
    total_cases: int
    passed_cases: int
    pass_rate: float
    results: list[RetrievalEvalCaseResult]
