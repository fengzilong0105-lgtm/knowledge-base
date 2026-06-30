from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path

from charset_normalizer import from_bytes
from kb_shared.enums import DocumentType
from kb_shared.types import ParsedDocument

TEXT_EXTENSIONS = {
    ".md": DocumentType.TEXT,
    ".markdown": DocumentType.TEXT,
    ".txt": DocumentType.TEXT,
    ".html": DocumentType.HTML,
    ".htm": DocumentType.HTML,
    ".json": DocumentType.TEXT,
    ".yaml": DocumentType.TEXT,
    ".yml": DocumentType.TEXT,
    ".csv": DocumentType.TEXT,
}


def parse_text_file(path: Path, title: str | None = None) -> ParsedDocument:
    raw = path.read_bytes()
    content_hash = hashlib.sha256(raw).hexdigest()
    text = _decode_bytes(raw)
    suffix = path.suffix.lower()
    document_type = TEXT_EXTENSIONS.get(suffix, DocumentType.OTHER)

    if suffix == ".json":
        text = _format_json(text)
    elif suffix in {".yaml", ".yml"}:
        text = _format_yaml(text)
    elif suffix == ".csv":
        text = _format_csv(text)
    elif suffix in {".html", ".htm"}:
        text = _strip_html(text)

    return ParsedDocument(
        title=title or path.name,
        document_type=document_type.value,
        content=text,
        file_path=str(path),
        content_hash=content_hash,
        metadata={"original_filename": path.name, "extension": suffix},
    )


def parse_text_file_if_supported(path: Path, title: str | None = None) -> ParsedDocument | None:
    if path.suffix.lower() not in TEXT_EXTENSIONS:
        return None
    return parse_text_file(path, title=title)


def _decode_bytes(raw: bytes) -> str:
    result = from_bytes(raw).best()
    if result is None:
        return raw.decode("utf-8", errors="replace")
    return str(result)


def _format_json(text: str) -> str:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return text
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _format_yaml(text: str) -> str:
    try:
        import yaml
    except ImportError:
        return text
    try:
        payload = yaml.safe_load(text)
    except Exception:
        return text
    return yaml.safe_dump(payload, allow_unicode=True, sort_keys=False)


def _format_csv(text: str) -> str:
    reader = csv.reader(io.StringIO(text))
    rows = [" | ".join(cell.strip() for cell in row) for row in reader]
    return "\n".join(rows)


def _strip_html(text: str) -> str:
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return text
    soup = BeautifulSoup(text, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup.get_text("\n", strip=True)
