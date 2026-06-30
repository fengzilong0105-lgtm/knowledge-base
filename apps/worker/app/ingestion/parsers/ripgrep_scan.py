from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path

from kb_shared.config import get_settings

from app.ingestion.parsers.code import (
    CODE_EXTENSIONS,
    IGNORE_DIR_NAMES,
    MAX_FILE_BYTES,
    SKIP_EXTENSIONS,
    _should_skip,
)

logger = logging.getLogger(__name__)


def ripgrep_available() -> bool:
    return shutil.which("rg") is not None


def list_source_files(root: Path, max_files: int | None = None) -> list[Path] | None:
    """List candidate source files via ripgrep. Returns None if rg is unavailable."""
    if not ripgrep_available():
        return None

    settings = get_settings()
    limit = max_files or settings.code_scan_max_files
    cmd = [
        "rg",
        "--files",
        "--follow",
        "--hidden",
        "--max-filesize",
        str(MAX_FILE_BYTES),
    ]

    for dir_name in sorted(IGNORE_DIR_NAMES):
        if "*" in dir_name:
            continue
        cmd.extend(["-g", f"!{dir_name}/**"])

    for ext in sorted(SKIP_EXTENSIONS):
        cmd.extend(["-g", f"!*{ext}"])

    try:
        result = subprocess.run(
            cmd,
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as exc:
        logger.warning("ripgrep execution failed: %s", exc)
        return None

    if result.returncode not in {0, 1}:
        logger.warning("ripgrep exited with code %s: %s", result.returncode, result.stderr.strip())
        return None

    files: list[Path] = []
    for line in result.stdout.splitlines():
        rel = line.strip()
        if not rel:
            continue
        path = (root / rel).resolve()
        if not path.is_file():
            continue
        if _should_skip(path, root):
            continue
        if path.suffix.lower() in SKIP_EXTENSIONS:
            continue
        suffix = path.suffix.lower()
        if suffix not in CODE_EXTENSIONS and not _is_text_candidate(path):
            continue
        files.append(path)
        if len(files) >= limit:
            break

    return sorted(files)


def _is_text_candidate(path: Path) -> bool:
    name = path.name.lower()
    return name in {"readme", "license", "changelog", "copying", "authors", "contributing"} or name.startswith(
        "readme."
    )
