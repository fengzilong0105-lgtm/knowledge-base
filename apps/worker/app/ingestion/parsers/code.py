from __future__ import annotations

import hashlib
from pathlib import Path

from kb_shared.config import get_settings
from kb_shared.enums import DocumentType
from kb_shared.types import ParsedDocument

from app.ingestion.parsers.text import parse_text_file_if_supported

CODE_EXTENSIONS = {
    ".py",
    ".java",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".go",
    ".rs",
    ".md",
    ".txt",
    ".json",
    ".yaml",
    ".yml",
    ".xml",
    ".html",
    ".css",
    ".sql",
    ".sh",
    ".ps1",
    ".vue",
    ".cs",
    ".cpp",
    ".h",
    ".c",
    ".rb",
    ".php",
    ".kt",
    ".swift",
    ".scala",
    ".gradle",
    ".properties",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
}

IGNORE_DIR_NAMES = {
    ".git",
    ".svn",
    ".hg",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    "target",
    ".idea",
    ".vscode",
    ".next",
    ".nuxt",
    "coverage",
    ".pytest_cache",
    ".mypy_cache",
    ".tox",
    ".eggs",
    "*.egg-info",
}

MAX_FILE_BYTES = 1_000_000

SKIP_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".bmp",
    ".svg",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".otf",
    ".zip",
    ".gz",
    ".tar",
    ".rar",
    ".7z",
    ".jar",
    ".class",
    ".pyc",
    ".pyo",
    ".o",
    ".so",
    ".dll",
    ".exe",
    ".bin",
    ".dat",
    ".pak",
    ".sqlite",
    ".db",
    ".mp3",
    ".mp4",
    ".wav",
    ".avi",
    ".mov",
    ".lock",
    ".map",
    ".min.js",
    ".min.css",
}

EXTENSIONLESS_TEXT_NAMES = {
    "readme",
    "license",
    "changelog",
    "copying",
    "authors",
    "contributing",
}


def _is_extensionless_text_file(path: Path) -> bool:
    name_lower = path.name.lower()
    if name_lower in EXTENSIONLESS_TEXT_NAMES:
        return True
    if name_lower.startswith("readme."):
        return True
    return False


def _parse_extensionless_text(path: Path, root: Path, title: str | None) -> ParsedDocument | None:
    if not _is_extensionless_text_file(path):
        return None
    raw = path.read_bytes()
    if len(raw) > MAX_FILE_BYTES:
        return None
    text = raw.decode("utf-8", errors="replace")
    relative = str(path.relative_to(root))
    return ParsedDocument(
        title=relative,
        document_type=DocumentType.TEXT.value,
        content=text,
        file_path=str(path),
        content_hash=hashlib.sha256(raw).hexdigest(),
        metadata={
            "relative_path": relative,
            "extension": "",
            "project_root": str(root),
            "project_title": title or root.name,
        },
    )


def parse_code_directory(path: Path, title: str | None = None) -> list[ParsedDocument]:
    if not path.exists():
        raise FileNotFoundError(f"目录不存在: {path}")
    if not path.is_dir():
        raise ValueError(f"不是目录: {path}")

    documents: list[ParsedDocument] = []
    for file_path in _iter_source_files(path):
        parsed = parse_text_file_if_supported(file_path)
        if parsed is not None:
            parsed.metadata["relative_path"] = str(file_path.relative_to(path))
            documents.append(parsed)
            continue

        extensionless = _parse_extensionless_text(file_path, path, title)
        if extensionless is not None:
            documents.append(extensionless)
            continue

        if file_path.suffix.lower() not in CODE_EXTENSIONS:
            continue

        raw = file_path.read_bytes()
        if len(raw) > MAX_FILE_BYTES:
            continue

        text = raw.decode("utf-8", errors="replace")
        relative = str(file_path.relative_to(path))
        documents.append(
            ParsedDocument(
                title=relative,
                document_type=DocumentType.CODE.value,
                content=text,
                file_path=str(file_path),
                content_hash=hashlib.sha256(raw).hexdigest(),
                metadata={
                    "relative_path": relative,
                    "extension": file_path.suffix.lower(),
                    "project_root": str(path),
                    "project_title": title or path.name,
                },
            )
        )

    if not documents:
        raise ValueError(f"目录中未找到可解析文件: {path}")
    return documents


def _iter_source_files(root: Path):
    settings = get_settings()
    if settings.code_scanner.lower() == "ripgrep":
        from app.ingestion.parsers.ripgrep_scan import list_source_files

        scanned = list_source_files(root, settings.code_scan_max_files)
        if scanned is not None:
            for path in scanned:
                yield path
            return

    count = 0
    max_files = settings.code_scan_max_files
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if _should_skip(path, root):
            continue
        if path.suffix.lower() in SKIP_EXTENSIONS:
            continue
        count += 1
        if count > max_files:
            break
        yield path


def _should_skip(path: Path, root: Path) -> bool:
    relative_parts = path.relative_to(root).parts
    for part in relative_parts[:-1]:
        if part in IGNORE_DIR_NAMES or part.endswith(".egg-info"):
            return True
    name = path.name
    if name.startswith(".") and name not in {".env.example"}:
        return True
    return False
