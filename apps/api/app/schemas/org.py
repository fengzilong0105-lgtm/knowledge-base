from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class WorkspaceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    created_at: datetime


class WorkspaceCurrentResponse(WorkspaceResponse):
    role: str | None = None
    auth_bypass: bool = False


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    slug: str | None = Field(default=None, min_length=1, max_length=64)
    description: str | None = None


class ProjectUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    workspace_id: int
    name: str
    slug: str
    description: str | None
    created_at: datetime
    role: str | None = None


class PaginatedProjects(BaseModel):
    items: list[ProjectResponse]
    total: int


class ProjectMemberAddRequest(BaseModel):
    email: EmailStr
    role: Literal["project_admin", "editor", "viewer"] = "viewer"


class ProjectMemberResponse(BaseModel):
    user_id: int
    email: str
    display_name: str
    role: str


class ProjectMemberListResponse(BaseModel):
    items: list[ProjectMemberResponse]
    total: int
