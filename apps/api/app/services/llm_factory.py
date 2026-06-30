from kb_shared.llm import LLMService

from app.services.runtime_settings import get_effective_llm_config


def get_llm_service() -> LLMService:
    return LLMService(get_effective_llm_config())
