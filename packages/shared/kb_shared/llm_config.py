from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from kb_shared.config import Settings, get_settings

LLMProvider = Literal["ollama", "openai"]


class LLMConfig(BaseModel):
    provider: LLMProvider = "ollama"
    model: str = "qwen2.5"
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    max_tokens: int = Field(default=4096, ge=256, le=32000)
    ollama_base_url: str = "http://localhost:11434"
    openai_api_key: str = ""
    openai_base_url: str = ""


def build_llm_config(
    overrides: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> LLMConfig:
    base = settings or get_settings()
    data = overrides or {}
    provider = str(data.get("provider", base.llm_provider)).lower()
    if provider not in ("ollama", "openai"):
        provider = "ollama"
    return LLMConfig(
        provider=provider,  # type: ignore[arg-type]
        model=str(data.get("model", base.llm_model)),
        temperature=float(data.get("temperature", base.llm_temperature)),
        max_tokens=int(data.get("max_tokens", base.llm_max_tokens)),
        ollama_base_url=str(data.get("ollama_base_url", base.ollama_base_url)),
        openai_api_key=str(data.get("openai_api_key", base.openai_api_key)),
        openai_base_url=str(data.get("openai_base_url", base.openai_base_url)),
    )


def mask_secret(value: str, visible: int = 4) -> str | None:
    if not value:
        return None
    if len(value) <= visible * 2:
        return "*" * len(value)
    return f"{value[:visible]}...{value[-visible:]}"
