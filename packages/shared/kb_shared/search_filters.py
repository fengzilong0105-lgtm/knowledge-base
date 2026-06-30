from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from qdrant_client.http import models as qmodels


@dataclass
class SearchFilters:
    source_id: int | None = None
    source_ids: list[int] | None = None
    source_type: str | None = None
    source_types: list[str] | None = None
    modality: str | None = None
    modalities: list[str] | None = None
    document_id: int | None = None
    project: str | None = None
    project_ids: list[int] | None = None

    def is_empty(self) -> bool:
        return not any(
            [
                self.source_id is not None,
                self.source_ids,
                self.source_type,
                self.source_types,
                self.modality,
                self.modalities,
                self.document_id is not None,
                self.project,
                self.project_ids,
            ]
        )

    def to_public_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {}
        if self.source_id is not None:
            data["source_id"] = self.source_id
        if self.source_ids:
            data["source_ids"] = self.source_ids
        if self.source_type:
            data["source_type"] = self.source_type
        if self.source_types:
            data["source_types"] = self.source_types
        if self.modality:
            data["modality"] = self.modality
        if self.modalities:
            data["modalities"] = self.modalities
        if self.document_id is not None:
            data["document_id"] = self.document_id
        if self.project:
            data["project"] = self.project
        if self.project_ids:
            data["project_ids"] = self.project_ids
        return data


def build_qdrant_filter(filters: SearchFilters | None) -> qmodels.Filter | None:
    if filters is None or filters.is_empty():
        return None

    must: list[qmodels.Condition] = []

    if filters.source_id is not None:
        must.append(
            qmodels.FieldCondition(
                key="source_id",
                match=qmodels.MatchValue(value=filters.source_id),
            )
        )

    source_ids = list(filters.source_ids or [])
    if filters.source_id is not None and filters.source_id not in source_ids:
        source_ids.append(filters.source_id)
    if source_ids:
        must.append(
            qmodels.FieldCondition(
                key="source_id",
                match=qmodels.MatchAny(any=sorted(set(source_ids))),
            )
        )

    if filters.document_id is not None:
        must.append(
            qmodels.FieldCondition(
                key="document_id",
                match=qmodels.MatchValue(value=filters.document_id),
            )
        )

    source_types = _collect_values(filters.source_type, filters.source_types)
    if source_types:
        must.append(
            qmodels.FieldCondition(
                key="source_type",
                match=qmodels.MatchAny(any=source_types),
            )
        )

    modalities = _collect_values(filters.modality, filters.modalities)
    if modalities:
        must.append(
            qmodels.FieldCondition(
                key="modality",
                match=qmodels.MatchAny(any=modalities),
            )
        )

    if filters.project:
        must.append(
            qmodels.FieldCondition(
                key="project",
                match=qmodels.MatchValue(value=filters.project),
            )
        )

    if filters.project_ids and not source_ids:
        must.append(
            qmodels.FieldCondition(
                key="project_id",
                match=qmodels.MatchAny(any=sorted(set(filters.project_ids))),
            )
        )

    return qmodels.Filter(must=must) if must else None


def _collect_values(single: str | None, many: list[str] | None) -> list[str]:
    values: list[str] = []
    if single:
        values.append(single)
    if many:
        values.extend(many)
    return sorted(set(values))
