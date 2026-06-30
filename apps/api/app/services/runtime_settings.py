from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from kb_shared.config import get_settings
from kb_shared.llm_config import LLMConfig, build_llm_config, mask_secret
from kb_shared.vision_config import VisionConfig, build_vision_config

logger = logging.getLogger(__name__)

LLM_CONFIG_KEY = "llm"
VISION_CONFIG_KEY = "vision"


def _config_path() -> Path:
    settings = get_settings()
    path = settings.project_root / "data" / "runtime-config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _read_all() -> dict[str, Any]:
    path = _config_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Failed to read runtime config: %s", exc)
        return {}


def _write_all(data: dict[str, Any]) -> None:
    path = _config_path()
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def read_llm_overrides() -> dict[str, Any]:
    return dict(_read_all().get(LLM_CONFIG_KEY) or {})


def has_runtime_llm_config() -> bool:
    return LLM_CONFIG_KEY in _read_all()


def get_effective_llm_config() -> LLMConfig:
    return build_llm_config(read_llm_overrides())


def get_env_default_llm_config() -> LLMConfig:
    return build_llm_config({})


def save_llm_overrides(updates: dict[str, Any]) -> LLMConfig:
    all_data = _read_all()
    current = dict(all_data.get(LLM_CONFIG_KEY) or {})
    merged = {**current, **updates}

    if not updates.get("openai_api_key"):
        if current.get("openai_api_key"):
            merged["openai_api_key"] = current["openai_api_key"]
        elif not merged.get("openai_api_key"):
            merged["openai_api_key"] = get_settings().openai_api_key

    all_data[LLM_CONFIG_KEY] = merged
    _write_all(all_data)
    return build_llm_config(merged)


def reset_llm_config() -> LLMConfig:
    all_data = _read_all()
    all_data.pop(LLM_CONFIG_KEY, None)
    _write_all(all_data)
    return get_env_default_llm_config()


def llm_config_to_public(config: LLMConfig, *, from_runtime: bool) -> dict[str, Any]:
    return {
        "provider": config.provider,
        "model": config.model,
        "temperature": config.temperature,
        "max_tokens": config.max_tokens,
        "ollama_base_url": config.ollama_base_url,
        "openai_base_url": config.openai_base_url,
        "openai_api_key_configured": bool(config.openai_api_key),
        "openai_api_key_masked": mask_secret(config.openai_api_key),
        "source": "runtime" if from_runtime else "env",
    }


def read_vision_overrides() -> dict[str, Any]:
    return dict(_read_all().get(VISION_CONFIG_KEY) or {})


def has_runtime_vision_config() -> bool:
    return VISION_CONFIG_KEY in _read_all()


def get_effective_vision_config() -> VisionConfig:
    overrides = read_vision_overrides()
    llm_overrides = read_llm_overrides()
    merged = dict(overrides)
    if not merged.get("openai_api_key") and llm_overrides.get("openai_api_key"):
        merged["openai_api_key"] = llm_overrides["openai_api_key"]
    if not merged.get("ollama_base_url") and llm_overrides.get("ollama_base_url"):
        merged["ollama_base_url"] = llm_overrides["ollama_base_url"]
    return build_vision_config(merged)


def get_env_default_vision_config() -> VisionConfig:
    return build_vision_config({})


def save_vision_overrides(updates: dict[str, Any]) -> VisionConfig:
    all_data = _read_all()
    current = dict(all_data.get(VISION_CONFIG_KEY) or {})
    merged = {**current, **updates}

    if not updates.get("openai_api_key"):
        if current.get("openai_api_key"):
            merged["openai_api_key"] = current["openai_api_key"]
        elif not merged.get("openai_api_key"):
            llm_key = read_llm_overrides().get("openai_api_key") or get_settings().openai_api_key
            merged["openai_api_key"] = llm_key

    all_data[VISION_CONFIG_KEY] = merged
    _write_all(all_data)
    return build_vision_config(merged)


def reset_vision_config() -> VisionConfig:
    all_data = _read_all()
    all_data.pop(VISION_CONFIG_KEY, None)
    _write_all(all_data)
    return get_env_default_vision_config()


def vision_config_to_public(config: VisionConfig, *, from_runtime: bool) -> dict[str, Any]:
    return {
        "enabled": config.enabled,
        "provider": config.provider,
        "model": config.model,
        "temperature": config.temperature,
        "max_tokens": config.max_tokens,
        "ollama_base_url": config.ollama_base_url,
        "openai_base_url": config.openai_base_url,
        "openai_api_key_configured": bool(config.openai_api_key),
        "openai_api_key_masked": mask_secret(config.openai_api_key),
        "ocr_provider": config.ocr_provider,
        "ocr_lang": config.ocr_lang,
        "source": "runtime" if from_runtime else "env",
    }
