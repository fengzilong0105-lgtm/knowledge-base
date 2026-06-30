from __future__ import annotations

import logging
from functools import lru_cache

from kb_shared.config import Settings, get_settings

logger = logging.getLogger(__name__)


class RerankService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._model: object | None = None

    @property
    def enabled(self) -> bool:
        return self.settings.rerank_enabled

    def _ensure_loaded(self) -> None:
        if self._model is not None or not self.enabled:
            return
        from sentence_transformers import CrossEncoder

        logger.info("Loading rerank model: %s", self.settings.rerank_model)
        self._model = CrossEncoder(self.settings.rerank_model)

    def rerank(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        if not self.enabled:
            return [0.0] * len(texts)

        self._ensure_loaded()
        assert self._model is not None
        pairs = [(query, text) for text in texts]
        scores = self._model.predict(pairs, show_progress_bar=False)  # type: ignore[union-attr]
        return [float(score) for score in scores]


@lru_cache
def get_rerank_service() -> RerankService:
    return RerankService()
