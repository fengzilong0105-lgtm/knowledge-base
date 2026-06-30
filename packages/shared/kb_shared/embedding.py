from __future__ import annotations

import logging
from functools import lru_cache

from kb_shared.config import Settings, get_settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._provider: str | None = None
        self._model: object | None = None
        self._dimension: int | None = None

    def _ensure_loaded(self) -> None:
        if self._provider is not None:
            return

        provider = self.settings.embedding_provider.lower()
        if provider == "openai":
            if not self.settings.openai_api_key:
                raise RuntimeError("OPENAI_API_KEY is required for openai embedding provider")
            self._provider = "openai"
            self._model = None
            self._dimension = 1536
            return

        from sentence_transformers import SentenceTransformer

        logger.info("Loading embedding model: %s", self.settings.embedding_model)
        model = SentenceTransformer(self.settings.embedding_model)
        self._provider = "local"
        self._model = model
        if hasattr(model, "get_embedding_dimension"):
            self._dimension = model.get_embedding_dimension()
        else:
            self._dimension = model.get_sentence_embedding_dimension()

    @property
    def dimension(self) -> int:
        self._ensure_loaded()
        assert self._dimension is not None
        return self._dimension

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        batch_size = max(1, self.settings.embedding_batch_size)
        if len(texts) <= batch_size:
            return self._embed_texts_batch(texts)

        results: list[list[float]] = []
        for offset in range(0, len(texts), batch_size):
            results.extend(self._embed_texts_batch(texts[offset : offset + batch_size]))
        return results

    def _embed_texts_batch(self, texts: list[str]) -> list[list[float]]:
        self._ensure_loaded()
        if self._provider == "openai":
            return self._embed_openai(texts)

        assert self._model is not None
        vectors = self._model.encode(  # type: ignore[union-attr]
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
            batch_size=min(len(texts), self.settings.embedding_batch_size),
        )
        return [vector.tolist() for vector in vectors]

    def embed_query(self, text: str) -> list[float]:
        self._ensure_loaded()
        query = text.strip()
        model_name = self.settings.embedding_model.lower()
        if self._provider != "openai" and "bge" in model_name:
            query = f"为这个句子生成表示以用于检索相关文章：{query}"
        return self.embed_texts([query])[0]

    def _embed_openai(self, texts: list[str]) -> list[list[float]]:
        from openai import OpenAI

        client = OpenAI(api_key=self.settings.openai_api_key)
        response = client.embeddings.create(
            model=self.settings.embedding_model,
            input=texts,
        )
        return [item.embedding for item in response.data]


@lru_cache
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()
