from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from kb_shared.enums import DocumentType
from kb_shared.types import ParsedDocument

logger = logging.getLogger(__name__)

DOCLING_EXTENSIONS = {
    ".pdf": DocumentType.PDF,
    ".docx": DocumentType.OFFICE,
    ".doc": DocumentType.OFFICE,
    ".pptx": DocumentType.OFFICE,
    ".ppt": DocumentType.OFFICE,
    ".xlsx": DocumentType.OFFICE,
    ".xls": DocumentType.OFFICE,
}


def is_docling_path(path: Path) -> bool:
    return path.suffix.lower() in DOCLING_EXTENSIONS


def parse_docling_file(path: Path, title: str | None = None) -> ParsedDocument:
    try:
        from docling.document_converter import DocumentConverter
    except ImportError as exc:
        raise RuntimeError(
            "PDF/Office 解析需要安装 docling，请在 worker 虚拟环境中执行: pip install docling"
        ) from exc

    path = path.resolve()
    raw = path.read_bytes()
    content_hash = hashlib.sha256(raw).hexdigest()
    suffix = path.suffix.lower()
    document_type = DOCLING_EXTENSIONS[suffix]

    logger.info("Docling parsing: %s", path)
    converter = DocumentConverter()
    result = converter.convert(str(path))
    content = result.document.export_to_markdown()
    if not content.strip():
        raise ValueError(f"Docling 未能从文件中提取正文: {path.name}")

    page_count = None
    if hasattr(result.document, "pages"):
        page_count = len(result.document.pages)

    metadata: dict = {
        "original_filename": path.name,
        "extension": suffix,
        "parser": "docling",
    }
    if page_count is not None:
        metadata["page_count"] = page_count

    return ParsedDocument(
        title=title or path.name,
        document_type=document_type.value,
        content=content,
        file_path=str(path),
        content_hash=content_hash,
        metadata=metadata,
    )
