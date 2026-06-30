from typing import Literal

from pydantic import BaseModel, Field


class LLMSettingsResponse(BaseModel):
    provider: Literal["ollama", "openai"]
    model: str
    temperature: float
    max_tokens: int
    ollama_base_url: str
    openai_base_url: str
    openai_api_key_configured: bool
    openai_api_key_masked: str | None = None
    source: Literal["runtime", "env"]


class LLMSettingsUpdate(BaseModel):
    provider: Literal["ollama", "openai"] | None = None
    model: str | None = Field(default=None, min_length=1, max_length=128)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=256, le=32000)
    ollama_base_url: str | None = Field(default=None, min_length=1, max_length=512)
    openai_base_url: str | None = Field(default=None, max_length=512)
    openai_api_key: str | None = Field(default=None, max_length=512)


class LLMTestResponse(BaseModel):
    status: str
    provider: str
    model: str
    detail: str | None = None


class OllamaModelsResponse(BaseModel):
    models: list[str]
    base_url: str


class VisionSettingsResponse(BaseModel):
    enabled: bool
    provider: Literal["ollama", "openai", "none"]
    model: str
    temperature: float
    max_tokens: int
    ollama_base_url: str
    openai_base_url: str
    openai_api_key_configured: bool
    openai_api_key_masked: str | None = None
    ocr_provider: Literal["paddleocr", "tesseract", "none"]
    ocr_lang: str
    source: Literal["runtime", "env"]


class VisionSettingsUpdate(BaseModel):
    enabled: bool | None = None
    provider: Literal["ollama", "openai", "none"] | None = None
    model: str | None = Field(default=None, min_length=1, max_length=128)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=256, le=8000)
    ollama_base_url: str | None = Field(default=None, min_length=1, max_length=512)
    openai_base_url: str | None = Field(default=None, max_length=512)
    openai_api_key: str | None = Field(default=None, max_length=512)
    ocr_provider: Literal["paddleocr", "tesseract", "none"] | None = None
    ocr_lang: str | None = Field(default=None, min_length=2, max_length=64)


class VisionTestResponse(BaseModel):
    status: str
    provider: str
    model: str
    detail: str | None = None
