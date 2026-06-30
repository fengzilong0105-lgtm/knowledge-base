from pydantic import BaseModel, Field


class AuditLogListItem(BaseModel):
    id: int
    workspace_id: int
    actor_user_id: int | None
    actor_display_name: str | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    detail: dict = Field(default_factory=dict)
    ip_address: str | None = None
    created_at: str


class PaginatedAuditLogs(BaseModel):
    items: list[AuditLogListItem]
    total: int
