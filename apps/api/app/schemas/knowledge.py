from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, computed_field

from kb_shared.enums import SourceStatus, SourceType, TaskStatus


class SourceConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    url: str | None = None
    local_path: str | None = None
    git_url: str | None = None
    file_path: str | None = None
    original_filename: str | None = None
    file_hash: str | None = None
    mime_type: str | None = None
    size_bytes: int | None = None


class KnowledgeSourceCreate(BaseModel):
    title: str = Field(min_length=1, max_length=512)
    source_type: SourceType
    project_id: int | None = None
    description: str | None = None
    config: SourceConfig = Field(default_factory=SourceConfig)


class KnowledgeSourceUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=512)
    description: str | None = None
    status: SourceStatus | None = None
    config: SourceConfig | None = None


class KnowledgeSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    created_by_user_id: int | None = None
    title: str
    source_type: str
    status: str
    sensitivity: str = "public"
    description: str | None
    config: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    size_bytes: int | None = None
    last_imported_at: datetime | None = None


class IngestionTaskCreate(BaseModel):
    source_id: int


class IngestionTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_id: int
    status: str
    rq_job_id: str | None
    error_message: str | None
    progress_message: str | None
    task_metadata: dict[str, Any]
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def duration_seconds(self) -> float | None:
        if not self.completed_at:
            return None
        start = self.started_at or self.created_at
        return round((self.completed_at - start).total_seconds(), 1)


class PaginatedSources(BaseModel):
    items: list[KnowledgeSourceResponse]
    total: int


class PaginatedTasks(BaseModel):
    items: list[IngestionTaskResponse]
    total: int
