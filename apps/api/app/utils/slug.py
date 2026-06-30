from __future__ import annotations

import re


def slugify(value: str, *, max_length: int = 64) -> str:
    cleaned = value.strip().lower()
    cleaned = re.sub(r"[^\w\s-]", "", cleaned, flags=re.UNICODE)
    cleaned = re.sub(r"[-\s]+", "-", cleaned).strip("-")
    if not cleaned:
        cleaned = "item"
    return cleaned[:max_length]
