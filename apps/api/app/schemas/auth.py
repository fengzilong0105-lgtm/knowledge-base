from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ProjectSummary(BaseModel):
    id: int
    name: str
    slug: str
    role: str | None = None


class WorkspaceSummary(BaseModel):
    id: int
    name: str
    slug: str
    role: str


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16, max_length=512)
    access_token: str | None = Field(
        default=None,
        description="Optional current access token to preserve active workspace (wid) on refresh",
    )


class SwitchWorkspaceRequest(BaseModel):
    workspace_id: int = Field(ge=1)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=16, max_length=512)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    display_name: str
    identity_provider: str
    status: str
    created_at: datetime


class UserMeResponse(UserResponse):
    workspace_id: int | None = None
    workspace_role: str | None = None
    workspaces: list[WorkspaceSummary] = Field(default_factory=list)
    projects: list[ProjectSummary] = Field(default_factory=list)
    auth_enabled: bool
    auth_bypass: bool = False
