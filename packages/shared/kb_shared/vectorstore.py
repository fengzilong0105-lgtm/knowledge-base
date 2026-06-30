from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any
from uuid import uuid4

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from kb_shared.config import Settings, get_settings
from kb_shared.search_filters import SearchFilters, build_qdrant_filter

logger = logging.getLogger(__name__)

PAYLOAD_INDEX_FIELDS: tuple[tuple[str, qmodels.PayloadSchemaType], ...] = (
    ("source_id", qmodels.PayloadSchemaType.INTEGER),
    ("project_id", qmodels.PayloadSchemaType.INTEGER),
    ("workspace_id", qmodels.PayloadSchemaType.INTEGER),
    ("document_id", qmodels.PayloadSchemaType.INTEGER),
    ("source_type", qmodels.PayloadSchemaType.KEYWORD),
    ("modality", qmodels.PayloadSchemaType.KEYWORD),
    ("project", qmodels.PayloadSchemaType.KEYWORD),
)


class QdrantStore:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client = QdrantClient(
            url=self.settings.qdrant_url,
            timeout=30,
            check_compatibility=False,
        )
        self._payload_indexes_ready = False

    @property
    def collection_name(self) -> str:
        return self.settings.qdrant_collection

    def ensure_collection(self, vector_size: int) -> None:
        collections = self.client.get_collections().collections
        names = {collection.name for collection in collections}
        if self.collection_name in names:
            info = self.client.get_collection(self.collection_name)
            current_size = info.config.params.vectors.size  # type: ignore[union-attr]
            if current_size != vector_size:
                raise RuntimeError(
                    f"Qdrant collection {self.collection_name} expects dim {current_size}, "
                    f"but embedding model produces {vector_size}"
                )
            self.ensure_payload_indexes()
            return

        logger.info(
            "Creating Qdrant collection %s (dim=%s)",
            self.collection_name,
            vector_size,
        )
        self.client.create_collection(
            collection_name=self.collection_name,
            vectors_config=qmodels.VectorParams(
                size=vector_size,
                distance=qmodels.Distance.COSINE,
            ),
        )
        self.ensure_payload_indexes()

    def ensure_payload_indexes(self) -> None:
        if self._payload_indexes_ready:
            return

        for field_name, field_schema in PAYLOAD_INDEX_FIELDS:
            try:
                self.client.create_payload_index(
                    collection_name=self.collection_name,
                    field_name=field_name,
                    field_schema=field_schema,
                )
            except Exception as exc:
                message = str(exc).lower()
                if "already exists" not in message and "exist" not in message:
                    logger.debug("Payload index %s skipped: %s", field_name, exc)

        self._payload_indexes_ready = True

    def upsert_chunk(
        self,
        *,
        point_id: str,
        vector: list[float],
        payload: dict[str, Any],
    ) -> str:
        self.client.upsert(
            collection_name=self.collection_name,
            points=[
                qmodels.PointStruct(
                    id=point_id,
                    vector=vector,
                    payload=payload,
                )
            ],
        )
        return point_id

    def upsert_chunks(
        self,
        points: list[dict[str, Any]],
        *,
        batch_size: int = 100,
    ) -> None:
        if not points:
            return

        for offset in range(0, len(points), batch_size):
            batch = points[offset : offset + batch_size]
            self.client.upsert(
                collection_name=self.collection_name,
                points=[
                    qmodels.PointStruct(
                        id=point["point_id"],
                        vector=point["vector"],
                        payload=point["payload"],
                    )
                    for point in batch
                ],
            )

    def search(
        self,
        query_vector: list[float],
        *,
        limit: int = 10,
        source_id: int | None = None,
        filters: SearchFilters | None = None,
    ) -> list[qmodels.ScoredPoint]:
        effective_filters = filters or SearchFilters()
        if source_id is not None and effective_filters.source_id is None:
            effective_filters.source_id = source_id
        query_filter = build_qdrant_filter(effective_filters)

        if hasattr(self.client, "query_points"):
            response = self.client.query_points(
                collection_name=self.collection_name,
                query=query_vector,
                limit=limit,
                query_filter=query_filter,
                with_payload=True,
            )
            return list(response.points)

        return self.client.search(
            collection_name=self.collection_name,
            query_vector=query_vector,
            limit=limit,
            query_filter=query_filter,
            with_payload=True,
        )


def new_point_id() -> str:
    return str(uuid4())


@lru_cache
def get_qdrant_store() -> QdrantStore:
    return QdrantStore()
