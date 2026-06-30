from __future__ import annotations

import hashlib
import logging
import os
import shutil
import stat
import subprocess
from pathlib import Path

from kb_shared.config import Settings
from kb_shared.types import ParsedDocument

from app.ingestion.parsers.code import parse_code_directory

logger = logging.getLogger(__name__)


def _ensure_git_available() -> None:
    try:
        subprocess.run(
            ["git", "--version"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(
            "Git 未安装或不在 PATH 中。请安装 Git 后再导入 git_repo 类型知识源。"
        ) from exc


def _clone_dir_for_url(git_url: str, settings: Settings) -> Path:
    url_hash = hashlib.sha256(git_url.encode("utf-8")).hexdigest()[:16]
    safe_name = git_url.rstrip("/").split("/")[-1].replace(".git", "")[:40]
    return settings.project_root / "data" / "parsed" / "git_repos" / f"{safe_name}_{url_hash}"


def _remove_tree(path: Path) -> None:
    if not path.exists():
        return

    def _onerror(func, target, _exc_info):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    shutil.rmtree(path, onerror=_onerror)
    if path.exists():
        subprocess.run(
            ["cmd", "/c", "rmdir", "/s", "/q", str(path)],
            check=False,
            capture_output=True,
            text=True,
        )


def clone_git_repo(git_url: str, settings: Settings) -> Path:
    _ensure_git_available()
    target_dir = _clone_dir_for_url(git_url, settings)

    if target_dir.exists():
        logger.info("Removing existing clone: %s", target_dir)
        _remove_tree(target_dir)

    target_dir.parent.mkdir(parents=True, exist_ok=True)
    depth = str(settings.git_clone_depth)

    logger.info("Cloning %s -> %s (depth=%s)", git_url, target_dir, depth)
    result = subprocess.run(
        ["git", "clone", "--depth", depth, git_url, str(target_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"Git clone 失败: {detail or git_url}")

    return target_dir


def parse_git_repo(
    git_url: str,
    settings: Settings,
    title: str | None = None,
) -> list[ParsedDocument]:
    clone_path = clone_git_repo(git_url, settings)
    documents = parse_code_directory(clone_path, title=title or clone_path.name)

    for doc in documents:
        doc.metadata["git_url"] = git_url
        doc.metadata["clone_path"] = str(clone_path)

    return documents
