"""Load API database modules without shadowing the worker's ``app`` package."""

from __future__ import annotations

import importlib
import sys
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import NamedTuple

_API_ROOT = Path(__file__).resolve().parents[2] / "api"
_SHARED_ROOT = Path(__file__).resolve().parents[3] / "packages" / "shared"


class IngestionDeps(NamedTuple):
    SessionLocal: type
    KnowledgeSource: type
    IngestionTask: type
    Document: type
    Chunk: type
    TaskStatus: type
    SourceType: type
    DocumentType: type
    ChunkModality: type


def _worker_app_modules() -> dict[str, ModuleType]:
    return {
        name: module
        for name, module in sys.modules.items()
        if name == "app" or name.startswith("app.")
    }


def _clear_app_modules() -> None:
    for name in list(sys.modules):
        if name == "app" or name.startswith("app."):
            del sys.modules[name]


def _load_api_modules():
    saved_worker_modules = _worker_app_modules()
    api_root = str(_API_ROOT)
    shared_root = str(_SHARED_ROOT)

    _clear_app_modules()
    original_path = sys.path.copy()
    try:
        if shared_root not in sys.path:
            sys.path.insert(0, shared_root)
        if api_root not in sys.path:
            sys.path.insert(0, api_root)

        session_mod = importlib.import_module("app.db.session")
        source_mod = importlib.import_module("app.db.models.knowledge_source")
        task_mod = importlib.import_module("app.db.models.ingestion_task")
        document_mod = importlib.import_module("app.db.models.document")
        chunk_mod = importlib.import_module("app.db.models.chunk")
        enums_mod = importlib.import_module("kb_shared.enums")
        return (
            session_mod.SessionLocal,
            source_mod.KnowledgeSource,
            task_mod.IngestionTask,
            document_mod.Document,
            chunk_mod.Chunk,
            enums_mod.TaskStatus,
            enums_mod.SourceType,
            enums_mod.DocumentType,
            enums_mod.ChunkModality,
        )
    finally:
        _clear_app_modules()
        sys.modules.update(saved_worker_modules)
        sys.path[:] = original_path


@lru_cache(maxsize=1)
def get_ingestion_deps() -> IngestionDeps:
    modules = _load_api_modules()
    return IngestionDeps(*modules)


@lru_cache(maxsize=1)
def get_db_deps():
    """Backward-compatible helper used by older worker code."""
    deps = get_ingestion_deps()
    return deps.SessionLocal, deps.IngestionTask, deps.TaskStatus
