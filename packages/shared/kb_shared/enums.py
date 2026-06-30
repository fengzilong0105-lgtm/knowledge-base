from enum import StrEnum


class SourceType(StrEnum):
    FILE = "file"
    URL = "url"
    CODE_DIR = "code_dir"
    GIT_REPO = "git_repo"
    IMAGE = "image"
    VIDEO = "video"


class SourceStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"
    ARCHIVED = "archived"


class TaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class DocumentType(StrEnum):
    TEXT = "text"
    PDF = "pdf"
    OFFICE = "office"
    HTML = "html"
    CODE = "code"
    IMAGE = "image"
    VIDEO = "video"
    OTHER = "other"


class ChunkModality(StrEnum):
    TEXT = "text"
    CODE = "code"
    OCR = "ocr"
    TRANSCRIPT = "transcript"
    IMAGE_DESC = "image_desc"


class UserStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


class IdentityProvider(StrEnum):
    LOCAL = "local"
    OIDC = "oidc"


class WorkspaceRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    GUEST = "guest"


class ProjectRole(StrEnum):
    PROJECT_OWNER = "project_owner"
    PROJECT_ADMIN = "project_admin"
    EDITOR = "editor"
    VIEWER = "viewer"


class AuditAction(StrEnum):
    AUTH_LOGIN = "auth.login"
    AUTH_LOGOUT = "auth.logout"
    PROJECT_CREATE = "project.create"
    PROJECT_DELETE = "project.delete"
    PROJECT_MEMBER_ADD = "project.member.add"
    PROJECT_MEMBER_REMOVE = "project.member.remove"
    SOURCE_CREATE = "source.create"
    SOURCE_DELETE = "source.delete"
    TASK_CREATE = "task.create"
    REPORT_CREATE = "report.create"
    REPORT_DELETE = "report.delete"
    SETTINGS_LLM_UPDATE = "settings.llm.update"
    SETTINGS_VISION_UPDATE = "settings.vision.update"


class AuditResourceType(StrEnum):
    AUTH = "auth"
    PROJECT = "project"
    SOURCE = "source"
    TASK = "task"
    REPORT = "report"
    SETTINGS = "settings"
