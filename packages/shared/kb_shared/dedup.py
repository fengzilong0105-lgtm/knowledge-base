from __future__ import annotations

from typing import Any, Callable, TypeVar

T = TypeVar("T")


def normalize_content_prefix(content: str, length: int = 180) -> str:
    cleaned = " ".join(content.split())
    return cleaned[:length].lower()


def deduplicate_items(
    items: list[T],
    *,
    max_per_document: int = 1,
    max_per_source: int = 3,
    get_document_id: Callable[[T], int],
    get_source_id: Callable[[T], int],
    get_content: Callable[[T], str],
    get_score: Callable[[T], float],
) -> tuple[list[T], int]:
    if not items:
        return [], 0

    sorted_items = sorted(items, key=get_score, reverse=True)
    selected: list[T] = []
    document_counts: dict[int, int] = {}
    source_counts: dict[int, int] = {}
    content_prefixes: set[str] = set()
    removed = 0

    for item in sorted_items:
        document_id = get_document_id(item)
        source_id = get_source_id(item)
        prefix = normalize_content_prefix(get_content(item))

        if document_counts.get(document_id, 0) >= max_per_document:
            removed += 1
            continue
        if source_counts.get(source_id, 0) >= max_per_source:
            removed += 1
            continue
        if prefix and prefix in content_prefixes:
            removed += 1
            continue

        document_counts[document_id] = document_counts.get(document_id, 0) + 1
        source_counts[source_id] = source_counts.get(source_id, 0) + 1
        if prefix:
            content_prefixes.add(prefix)
        selected.append(item)

    return selected, removed
