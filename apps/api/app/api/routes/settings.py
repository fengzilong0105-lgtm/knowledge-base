from fastapi import APIRouter, Depends, HTTPException
from kb_shared.llm import LLMError, LLMService, list_ollama_models
from kb_shared.llm_config import LLMConfig
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.settings import (
    LLMSettingsResponse,
    LLMSettingsUpdate,
    LLMTestResponse,
    OllamaModelsResponse,
    VisionSettingsResponse,
    VisionSettingsUpdate,
    VisionTestResponse,
)
from app.services import audit_service, runtime_settings
from app.services.policy import AccessContext, enforce_workspace_admin, get_access_context
from kb_shared.enums import AuditAction, AuditResourceType
from kb_shared.vision import VisionService
from kb_shared.vision_config import VisionConfig

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/llm", response_model=LLMSettingsResponse)
def get_llm_settings() -> LLMSettingsResponse:
    config = runtime_settings.get_effective_llm_config()
    public = runtime_settings.llm_config_to_public(
        config,
        from_runtime=runtime_settings.has_runtime_llm_config(),
    )
    return LLMSettingsResponse(**public)


@router.put("/llm", response_model=LLMSettingsResponse)
def update_llm_settings(
    payload: LLMSettingsUpdate,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> LLMSettingsResponse:
    enforce_workspace_admin(ctx)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No settings provided")

    if "openai_api_key" in updates and not updates["openai_api_key"]:
        updates.pop("openai_api_key")

    config = runtime_settings.save_llm_overrides(updates)
    audit_service.log(
        db,
        ctx,
        AuditAction.SETTINGS_LLM_UPDATE,
        AuditResourceType.SETTINGS,
        detail={"fields": sorted(updates.keys())},
    )
    db.commit()
    public = runtime_settings.llm_config_to_public(config, from_runtime=True)
    return LLMSettingsResponse(**public)


@router.delete("/llm", response_model=LLMSettingsResponse)
def reset_llm_settings(
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> LLMSettingsResponse:
    enforce_workspace_admin(ctx)
    config = runtime_settings.reset_llm_config()
    audit_service.log(
        db,
        ctx,
        AuditAction.SETTINGS_LLM_UPDATE,
        AuditResourceType.SETTINGS,
        detail={"reset": True},
    )
    db.commit()
    public = runtime_settings.llm_config_to_public(config, from_runtime=False)
    return LLMSettingsResponse(**public)


@router.post("/llm/test", response_model=LLMTestResponse)
def test_llm_settings(payload: LLMSettingsUpdate | None = None) -> LLMTestResponse:
    current = runtime_settings.get_effective_llm_config()
    if payload:
        updates = payload.model_dump(exclude_unset=True)
        if not updates.get("openai_api_key"):
            updates.pop("openai_api_key", None)
        merged = current.model_dump()
        merged.update(updates)
        config = LLMConfig.model_validate(merged)
    else:
        config = current

    service = LLMService(config)
    health = service.check_health()
    if health.get("status") != "ok":
        return LLMTestResponse(
            status="unavailable",
            provider=health.get("provider", service.provider),
            model=service.model,
            detail=health.get("detail"),
        )

    try:
        reply = service.chat(
            [
                {
                    "role": "user",
                    "content": "请只回复 OK 两个字母，不要输出其他内容。",
                }
            ],
            json_mode=False,
            max_tokens=256,
        )
        detail = f"连通成功，模型回复: {reply.strip()[:80]}"
        return LLMTestResponse(
            status="ok",
            provider=service.provider,
            model=service.model,
            detail=detail,
        )
    except LLMError as exc:
        return LLMTestResponse(
            status="unavailable",
            provider=service.provider,
            model=service.model,
            detail=str(exc),
        )


@router.get("/llm/ollama-models", response_model=OllamaModelsResponse)
def get_ollama_models(base_url: str | None = None) -> OllamaModelsResponse:
    config = runtime_settings.get_effective_llm_config()
    url = base_url or config.ollama_base_url
    try:
        models = list_ollama_models(url)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"无法连接 Ollama: {exc}") from exc
    return OllamaModelsResponse(models=models, base_url=url)


@router.get("/vision", response_model=VisionSettingsResponse)
def get_vision_settings() -> VisionSettingsResponse:
    config = runtime_settings.get_effective_vision_config()
    public = runtime_settings.vision_config_to_public(
        config,
        from_runtime=runtime_settings.has_runtime_vision_config(),
    )
    return VisionSettingsResponse(**public)


@router.put("/vision", response_model=VisionSettingsResponse)
def update_vision_settings(
    payload: VisionSettingsUpdate,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> VisionSettingsResponse:
    enforce_workspace_admin(ctx)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No settings provided")

    if "openai_api_key" in updates and not updates["openai_api_key"]:
        updates.pop("openai_api_key")

    config = runtime_settings.save_vision_overrides(updates)
    audit_service.log(
        db,
        ctx,
        AuditAction.SETTINGS_VISION_UPDATE,
        AuditResourceType.SETTINGS,
        detail={"fields": sorted(updates.keys())},
    )
    db.commit()
    public = runtime_settings.vision_config_to_public(config, from_runtime=True)
    return VisionSettingsResponse(**public)


@router.delete("/vision", response_model=VisionSettingsResponse)
def reset_vision_settings(
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
) -> VisionSettingsResponse:
    enforce_workspace_admin(ctx)
    config = runtime_settings.reset_vision_config()
    audit_service.log(
        db,
        ctx,
        AuditAction.SETTINGS_VISION_UPDATE,
        AuditResourceType.SETTINGS,
        detail={"reset": True},
    )
    db.commit()
    public = runtime_settings.vision_config_to_public(config, from_runtime=False)
    return VisionSettingsResponse(**public)


@router.post("/vision/test", response_model=VisionTestResponse)
def test_vision_settings(payload: VisionSettingsUpdate | None = None) -> VisionTestResponse:
    current = runtime_settings.get_effective_vision_config()
    if payload:
        updates = payload.model_dump(exclude_unset=True)
        if not updates.get("openai_api_key"):
            updates.pop("openai_api_key", None)
        merged = current.model_dump()
        merged.update(updates)
        config = VisionConfig.model_validate(merged)
    else:
        config = current

    service = VisionService(config)
    health = service.check_health()
    if health.get("status") != "ok":
        return VisionTestResponse(
            status=health.get("status", "unavailable"),
            provider=health.get("provider", config.provider),
            model=config.model,
            detail=health.get("detail"),
        )

    return VisionTestResponse(
        status="ok",
        provider=config.provider,
        model=config.model,
        detail="视觉模型配置可用（导入图片时将调用视觉描述）",
    )
