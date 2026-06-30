from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from kb_shared.config import Settings, get_settings

VisionProvider = Literal["ollama", "openai", "none"]
OcrProvider = Literal["paddleocr", "tesseract", "none"]


class VisionConfig(BaseModel):
    enabled: bool = True
    provider: VisionProvider = "ollama"
    model: str = "llava"
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int = Field(default=2048, ge=256, le=8000)
    ollama_base_url: str = "http://localhost:11434"
    openai_api_key: str = ""
    openai_base_url: str = ""
    ocr_provider: OcrProvider = "tesseract"
    ocr_lang: str = "chi_sim+eng"


def build_vision_config(
    overrides: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> VisionConfig:
    base = settings or get_settings()
    data = overrides or {}
    provider = str(data.get("provider", base.vision_provider)).lower()
    if provider not in ("ollama", "openai", "none"):
        provider = "ollama"
    ocr_provider = str(data.get("ocr_provider", base.ocr_provider)).lower()
    if ocr_provider not in ("paddleocr", "tesseract", "none"):
        ocr_provider = "tesseract"
    return VisionConfig(
        enabled=bool(data.get("enabled", base.vision_enabled)),
        provider=provider,  # type: ignore[arg-type]
        model=str(data.get("model", base.vision_model)),
        temperature=float(data.get("temperature", base.vision_temperature)),
        max_tokens=int(data.get("max_tokens", base.vision_max_tokens)),
        ollama_base_url=str(data.get("ollama_base_url", base.ollama_base_url)),
        openai_api_key=str(data.get("openai_api_key", base.openai_api_key)),
        openai_base_url=str(data.get("openai_base_url", base.openai_base_url)),
        ocr_provider=ocr_provider,  # type: ignore[arg-type]
        ocr_lang=str(data.get("ocr_lang", base.ocr_lang)),
    )
