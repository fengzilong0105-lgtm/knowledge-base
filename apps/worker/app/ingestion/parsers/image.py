from __future__ import annotations

import hashlib
from pathlib import Path

from kb_shared.enums import DocumentType
from kb_shared.image_utils import get_image_dimensions, guess_image_mime, is_image_path
from kb_shared.ocr import get_ocr_service
from kb_shared.types import ParsedDocument
from kb_shared.vision import get_vision_service


def parse_image_file(
    path: Path,
    title: str | None = None,
    *,
    relative_path: str | None = None,
) -> ParsedDocument:
    if not is_image_path(path):
        raise ValueError(f"Unsupported image format: {path.suffix}")

    raw = path.read_bytes()
    content_hash = hashlib.sha256(raw).hexdigest()
    mime_type = guess_image_mime(path)
    width, height = get_image_dimensions(path)

    ocr_service = get_ocr_service()
    vision_service = get_vision_service()

    ocr_result = ocr_service.extract_text(path)
    vision_result = vision_service.describe_image(path) if vision_service.enabled else None

    sections: list[str] = []
    if ocr_result.text:
        sections.append(f"[OCR 文本]\n{ocr_result.text}")
    if vision_result and vision_result.description:
        sections.append(f"[视觉描述]\n{vision_result.description}")

    combined = "\n\n".join(sections).strip()
    if not combined:
        combined = f"图片文件: {path.name}"

    metadata = {
        "original_filename": path.name,
        "mime_type": mime_type,
        "image_width": width,
        "image_height": height,
        "ocr_text": ocr_result.text,
        "ocr_provider": ocr_result.provider,
        "ocr_line_count": ocr_result.line_count,
        "ocr_confidence": ocr_result.confidence,
        "ocr_error": ocr_result.error,
        "vision_description": vision_result.description if vision_result else "",
        "vision_provider": vision_result.provider if vision_result else "none",
        "vision_model": vision_result.model if vision_result else "",
        "vision_error": vision_result.error if vision_result else None,
    }

    stored_path = relative_path or str(path).replace("\\", "/")
    metadata["image_path"] = stored_path

    return ParsedDocument(
        title=title or path.name,
        document_type=DocumentType.IMAGE.value,
        content=combined,
        file_path=stored_path,
        content_hash=content_hash,
        metadata=metadata,
    )
