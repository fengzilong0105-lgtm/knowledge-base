from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_ENV_FILE = _PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE) if _ENV_FILE.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="local", alias="APP_ENV")
    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=8000, alias="API_PORT")

    database_url: str = Field(
        default="postgresql+psycopg://kb:kb@localhost:5432/kb",
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")

    qdrant_url: str = Field(default="http://localhost:6333", alias="QDRANT_URL")
    qdrant_collection: str = Field(
        default="local_knowledge", alias="QDRANT_COLLECTION"
    )

    storage_backend: str = Field(default="local", alias="STORAGE_BACKEND")
    local_storage_path: str = Field(
        default="./data/uploads", alias="LOCAL_STORAGE_PATH"
    )
    minio_endpoint: str = Field(
        default="http://localhost:9000", alias="MINIO_ENDPOINT"
    )
    minio_access_key: str = Field(default="minioadmin", alias="MINIO_ACCESS_KEY")
    minio_secret_key: str = Field(default="minioadmin", alias="MINIO_SECRET_KEY")
    minio_bucket: str = Field(default="knowledge-base", alias="MINIO_BUCKET")

    embedding_provider: str = Field(default="local_bge", alias="EMBEDDING_PROVIDER")
    embedding_model: str = Field(
        default="BAAI/bge-small-zh-v1.5",
        alias="EMBEDDING_MODEL",
    )
    chunk_size: int = Field(default=800, alias="CHUNK_SIZE")
    chunk_overlap: int = Field(default=100, alias="CHUNK_OVERLAP")
    embedding_batch_size: int = Field(default=64, alias="EMBEDDING_BATCH_SIZE")
    git_clone_depth: int = Field(default=1, alias="GIT_CLONE_DEPTH")

    rerank_enabled: bool = Field(default=True, alias="RERANK_ENABLED")
    rerank_model: str = Field(
        default="BAAI/bge-reranker-v2-m3",
        alias="RERANK_MODEL",
    )
    search_candidates_multiplier: int = Field(
        default=3,
        alias="SEARCH_CANDIDATES_MULTIPLIER",
    )

    hybrid_search_enabled: bool = Field(default=True, alias="HYBRID_SEARCH_ENABLED")
    hybrid_keyword_limit: int = Field(default=40, alias="HYBRID_KEYWORD_LIMIT")
    search_dedup_enabled: bool = Field(default=True, alias="SEARCH_DEDUP_ENABLED")
    search_max_per_document: int = Field(default=1, alias="SEARCH_MAX_PER_DOCUMENT")
    search_max_per_source: int = Field(default=3, alias="SEARCH_MAX_PER_SOURCE")

    code_scanner: str = Field(default="ripgrep", alias="CODE_SCANNER")
    code_chunk_strategy: str = Field(default="tree_sitter", alias="CODE_CHUNK_STRATEGY")
    code_scan_max_files: int = Field(default=5000, alias="CODE_SCAN_MAX_FILES")

    llm_provider: str = Field(default="ollama", alias="LLM_PROVIDER")
    llm_model: str = Field(default="qwen2.5", alias="LLM_MODEL")
    llm_temperature: float = Field(default=0.3, alias="LLM_TEMPERATURE")
    llm_max_tokens: int = Field(default=4096, alias="LLM_MAX_TOKENS")
    ollama_base_url: str = Field(
        default="http://localhost:11434", alias="OLLAMA_BASE_URL"
    )
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_base_url: str = Field(default="", alias="OPENAI_BASE_URL")

    advice_evidence_limit: int = Field(default=8, alias="ADVICE_EVIDENCE_LIMIT")
    advice_max_retries: int = Field(default=2, alias="ADVICE_MAX_RETRIES")

    ocr_provider: str = Field(default="tesseract", alias="OCR_PROVIDER")
    ocr_lang: str = Field(default="chi_sim+eng", alias="OCR_LANG")

    vision_enabled: bool = Field(default=True, alias="VISION_ENABLED")
    vision_provider: str = Field(default="ollama", alias="VISION_PROVIDER")
    vision_model: str = Field(default="llava", alias="VISION_MODEL")
    vision_temperature: float = Field(default=0.2, alias="VISION_TEMPERATURE")
    vision_max_tokens: int = Field(default=2048, alias="VISION_MAX_TOKENS")

    whisper_model: str = Field(default="medium", alias="WHISPER_MODEL")

    max_upload_mb: int = Field(default=1024, alias="MAX_UPLOAD_MB")
    max_crawl_depth: int = Field(default=1, alias="MAX_CRAWL_DEPTH")

    auth_enabled: bool = Field(default=False, alias="AUTH_ENABLED")
    auth_default_user_id: int = Field(default=1, alias="AUTH_DEFAULT_USER_ID")
    auth_default_workspace_id: int = Field(default=1, alias="AUTH_DEFAULT_WORKSPACE_ID")
    auth_allow_registration: bool = Field(default=True, alias="AUTH_ALLOW_REGISTRATION")
    jwt_secret: str = Field(default="change-me-in-production", alias="JWT_SECRET")
    jwt_access_expire_minutes: int = Field(default=60, alias="JWT_ACCESS_EXPIRE_MINUTES")
    jwt_refresh_expire_days: int = Field(default=14, alias="JWT_REFRESH_EXPIRE_DAYS")

    api_ssl_certfile: str | None = Field(default=None, alias="API_SSL_CERTFILE")
    api_ssl_keyfile: str | None = Field(default=None, alias="API_SSL_KEYFILE")
    require_https: bool = Field(default=False, alias="REQUIRE_HTTPS")

    rq_queue_name: str = Field(default="default", alias="RQ_QUEUE_NAME")
    worker_name: str | None = Field(default=None, alias="WORKER_NAME")
    worker_ingestion_lock_timeout: int = Field(default=7200, alias="WORKER_INGESTION_LOCK_TIMEOUT")

    @property
    def project_root(self) -> Path:
        return _PROJECT_ROOT

    @property
    def storage_root(self) -> Path:
        path = Path(self.local_storage_path)
        if path.is_absolute():
            return path
        return _PROJECT_ROOT / path


@lru_cache
def get_settings() -> Settings:
    return Settings()
