from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from kb_shared.config import get_settings
from kb_shared.llm_config import LLMConfig, build_llm_config
from kb_shared.vision_config import VisionConfig, build_vision_config

logger = logging.getLogger(__name__)


def config_path() -> Path:
    settings = get_settings()
    path = settings.project_root / "data" / "runtime-config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def read_all() -> dict[str, Any]:
    path = config_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Failed to read runtime config: %s", exc)
        return {}


def read_section(key: str) -> dict[str, Any]:
    return dict(read_all().get(key) or {})


def has_section(key: str) -> bool:
    return key in read_all()


def get_effective_llm_config() -> LLMConfig:
    return build_llm_config(read_section("llm"))


def get_effective_vision_config() -> VisionConfig:
    overrides = read_section("vision")
    llm_overrides = read_section("llm")
    merged = dict(overrides)
    if not merged.get("openai_api_key") and llm_overrides.get("openai_api_key"):
        merged["openai_api_key"] = llm_overrides["openai_api_key"]
    if not merged.get("ollama_base_url") and llm_overrides.get("ollama_base_url"):
        merged["ollama_base_url"] = llm_overrides["ollama_base_url"]
    return build_vision_config(merged)
