from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


def build_search_payload(
    *,
    chunk_id: int,
    document_id: int,
    source: Any,
    document: Any,
    parsed: Any,
    chunk_data: Any,
    content: str,
    content_preview_len: int = 2000,
) -> dict[str, Any]:
    chunk_metadata = getattr(chunk_data, "metadata", None) or {}
    source_config = getattr(source, "config", None) or {}
    parsed_metadata = getattr(parsed, "metadata", None) or {}

    modality = chunk_metadata.get("modality")
    url = parsed_metadata.get("url") or source_config.get("url")
    page = parsed_metadata.get("page")
    project = source_config.get("project") or getattr(source, "title", None)
    project_id = getattr(source, "project_id", None)
    workspace_id = None
    if project_id is not None and hasattr(source, "project") and source.project is not None:
        workspace_id = source.project.workspace_id
    elif project_id is not None:
        workspace_id = source_config.get("workspace_id")

    return {
        "chunk_id": chunk_id,
        "document_id": document_id,
        "source_id": source.id,
        "project_id": project_id,
        "workspace_id": workspace_id,
        "source_title": source.title,
        "source_type": source.source_type,
        "document_title": document.title,
        "file_path": parsed.file_path,
        "url": url,
        "page": page,
        "project": project,
        "modality": modality,
        "chunk_kind": chunk_metadata.get("chunk_kind"),
        "image_path": chunk_metadata.get("image_path"),
        "symbol_name": chunk_metadata.get("symbol_name"),
        "start_line": chunk_metadata.get("start_line"),
        "end_line": chunk_metadata.get("end_line"),
        "indexed_at": datetime.now(UTC).isoformat(),
        "content": content[:content_preview_len],
    }
