from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from kb_shared.chunking import chunk_code, chunk_markdown, chunk_text
from kb_shared.config import get_settings
from kb_shared.embedding import get_embedding_service
from kb_shared.enums import ChunkModality, DocumentType, SourceType
from kb_shared.source_lock import source_ingestion_lock
from kb_shared.types import ParsedDocument, TextChunk
from kb_shared.search_payload import build_search_payload
from kb_shared.vectorstore import get_qdrant_store, new_point_id

from app.api_db import get_ingestion_deps
from app.ingestion.parsers.code import parse_code_directory
from app.ingestion.parsers.docling_parser import is_docling_path, parse_docling_file
from app.ingestion.parsers.git import parse_git_repo
from app.ingestion.parsers.image import parse_image_file
from app.ingestion.parsers.text import parse_text_file
from app.ingestion.parsers.url import parse_url

logger = logging.getLogger(__name__)


@dataclass
class _PendingChunk:
    document: object
    parsed: ParsedDocument
    chunk_data: TextChunk


def run_ingestion_pipeline(task_id: int) -> str:
    deps = get_ingestion_deps()
    settings = get_settings()
    db = deps.SessionLocal()
    embedding = get_embedding_service()
    vectorstore = get_qdrant_store()

    try:
        task = db.get(deps.IngestionTask, task_id)
        if not task:
            raise ValueError(f"Ingestion task {task_id} not found")

        source = db.get(deps.KnowledgeSource, task.source_id)
        if not source:
            raise ValueError(f"Knowledge source {task.source_id} not found")

        with source_ingestion_lock(
            settings.redis_url,
            source.id,
            lock_timeout_seconds=settings.worker_ingestion_lock_timeout,
        ):
            return _run_ingestion_locked(
                db,
                deps,
                task,
                source,
                settings,
                embedding,
                vectorstore,
            )
    except Exception as exc:
        db.rollback()
        task = db.get(deps.IngestionTask, task_id)
        if task:
            task.status = deps.TaskStatus.FAILED.value
            task.error_message = str(exc)
            task.completed_at = datetime.now(UTC)
            db.commit()
        logger.exception("Ingestion task %s failed", task_id)
        raise
    finally:
        db.close()


def _run_ingestion_locked(
    db,
    deps,
    task,
    source,
    settings,
    embedding,
    vectorstore,
) -> str:
    _set_task_status(
        db,
        task,
        deps.TaskStatus.RUNNING,
        "正在解析知识源...",
        started_at=datetime.now(UTC),
    )

    parsed_docs = _parse_source(source, settings)
    total_bytes = _estimate_total_bytes(parsed_docs, source)
    _set_task_status(
        db,
        task,
        deps.TaskStatus.RUNNING,
        f"已解析 {len(parsed_docs)} 个文档，开始切片与索引...",
    )

    vectorstore.ensure_collection(embedding.dimension)
    total_chunks = 0
    pending: list[_PendingChunk] = []
    batch_size = max(1, settings.embedding_batch_size)

    for doc_index, parsed in enumerate(parsed_docs, start=1):
        document = deps.Document(
            source_id=source.id,
            task_id=task.id,
            document_type=parsed.document_type,
            title=parsed.title,
            file_path=parsed.file_path,
            content_hash=parsed.content_hash,
            doc_metadata=parsed.metadata,
        )
        db.add(document)
        db.commit()
        db.refresh(document)

        chunks = _chunk_document(parsed, settings)
        for chunk_data in chunks:
            pending.append(_PendingChunk(document=document, parsed=parsed, chunk_data=chunk_data))
            if len(pending) >= batch_size:
                total_chunks += _flush_chunk_batch(
                    db,
                    deps,
                    source,
                    embedding,
                    vectorstore,
                    pending,
                )
                pending.clear()
                _set_task_status(
                    db,
                    task,
                    deps.TaskStatus.RUNNING,
                    f"已索引 {total_chunks} 个切片（文档 {doc_index}/{len(parsed_docs)}）...",
                )

    if pending:
        total_chunks += _flush_chunk_batch(
            db,
            deps,
            source,
            embedding,
            vectorstore,
            pending,
        )
        pending.clear()

    task.status = deps.TaskStatus.COMPLETED.value
    task.completed_at = datetime.now(UTC)
    task.progress_message = (
        f"导入完成：{len(parsed_docs)} 个文档，{total_chunks} 个切片已写入 Qdrant"
    )
    task.task_metadata = {
        "document_count": len(parsed_docs),
        "chunk_count": total_chunks,
        "total_bytes": total_bytes,
    }
    db.commit()
    return task.progress_message


def _flush_chunk_batch(
    db,
    deps,
    source,
    embedding,
    vectorstore,
    batch: list[_PendingChunk],
) -> int:
    texts = [item.chunk_data.content for item in batch]
    vectors = embedding.embed_texts(texts)

    staged: list[tuple[object, str, list[float], _PendingChunk]] = []
    for item, vector in zip(batch, vectors, strict=True):
        point_id = new_point_id()
        chunk_row = deps.Chunk(
            document_id=item.document.id,
            modality=_chunk_modality_for_item(item.parsed, item.chunk_data),
            content=item.chunk_data.content,
            chunk_index=item.chunk_data.metadata.get("chunk_index", 0),
            qdrant_point_id=point_id,
            chunk_metadata={
                **item.chunk_data.metadata,
                "source_id": source.id,
                "source_title": source.title,
                "source_type": source.source_type,
                "document_id": item.document.id,
                "document_title": item.document.title,
                "file_path": item.parsed.file_path,
            },
        )
        db.add(chunk_row)
        staged.append((chunk_row, point_id, vector, item))

    db.flush()

    qdrant_points: list[dict] = []
    for chunk_row, point_id, vector, item in staged:
        qdrant_points.append(
            {
                "point_id": point_id,
                "vector": vector,
                "payload": build_search_payload(
                    chunk_id=chunk_row.id,
                    document_id=item.document.id,
                    source=source,
                    document=item.document,
                    parsed=item.parsed,
                    chunk_data=item.chunk_data,
                    content=item.chunk_data.content,
                ),
            }
        )

    db.commit()
    vectorstore.upsert_chunks(qdrant_points)
    return len(batch)


def _estimate_total_bytes(parsed_docs: list[ParsedDocument], source) -> int:
    config = source.config or {}
    if config.get("size_bytes"):
        return int(config["size_bytes"])

    for parsed in parsed_docs:
        clone_path = parsed.metadata.get("clone_path")
        if clone_path:
            return _directory_size(Path(clone_path))

    total = 0
    seen: set[str] = set()
    for parsed in parsed_docs:
        if not parsed.file_path or parsed.file_path in seen:
            continue
        seen.add(parsed.file_path)
        try:
            total += Path(parsed.file_path).stat().st_size
        except OSError:
            continue
    return total


def _directory_size(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for root, _dirs, files in os.walk(path):
        if ".git" in root.split(os.sep):
            continue
        for name in files:
            try:
                total += (Path(root) / name).stat().st_size
            except OSError:
                continue
    return total


def _set_task_status(
    db,
    task,
    status,
    message: str,
    *,
    started_at: datetime | None = None,
) -> None:
    task.status = status.value
    task.progress_message = message
    if started_at is not None:
        task.started_at = started_at
    db.commit()


def _parse_source(source, settings) -> list[ParsedDocument]:
    config = source.config or {}
    source_type = source.source_type

    if source_type == SourceType.URL.value:
        url = config.get("url")
        if not url:
            raise ValueError("URL 知识源缺少 config.url")
        return [parse_url(url, title=source.title)]

    if source_type == SourceType.IMAGE.value:
        file_path = config.get("file_path")
        if not file_path:
            raise ValueError("图片知识源缺少 config.file_path")
        path = _resolve_path(file_path, settings)
        relative_path = _relative_storage_path(path, settings)
        return [parse_image_file(path, title=source.title, relative_path=relative_path)]

    if source_type == SourceType.FILE.value:
        file_path = config.get("file_path")
        if not file_path:
            raise ValueError("文件知识源缺少 config.file_path")
        path = _resolve_path(file_path, settings)
        if is_docling_path(path):
            return [parse_docling_file(path, title=source.title)]
        return [parse_text_file(path, title=source.title)]

    if source_type == SourceType.CODE_DIR.value:
        local_path = config.get("local_path")
        if not local_path:
            raise ValueError("代码目录知识源缺少 config.local_path")
        return parse_code_directory(Path(local_path).expanduser().resolve(), title=source.title)

    if source_type == SourceType.GIT_REPO.value:
        git_url = config.get("git_url")
        if not git_url:
            raise ValueError("Git 仓库知识源缺少 config.git_url")
        documents = parse_git_repo(git_url, settings, title=source.title)
        return documents

    raise ValueError(f"暂不支持的知识源类型: {source_type}")


def _resolve_path(file_path: str, settings) -> Path:
    path = Path(file_path)
    if not path.is_absolute():
        path = settings.project_root / path
    path = path.resolve()
    if not path.exists():
        raise FileNotFoundError(f"文件不存在: {path}")
    return path


def _relative_storage_path(path: Path, settings) -> str:
    try:
        return str(path.relative_to(settings.project_root)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def _chunk_document(parsed: ParsedDocument, settings) -> list[TextChunk]:
    base_metadata = {
        "document_title": parsed.title,
        "file_path": parsed.file_path,
        **parsed.metadata,
    }
    chunk_size = settings.chunk_size
    chunk_overlap = settings.chunk_overlap

    if parsed.document_type == DocumentType.IMAGE.value:
        return _chunk_image_document(parsed, settings)

    if parsed.document_type == DocumentType.CODE.value:
        if settings.code_chunk_strategy.lower() == "tree_sitter":
            from app.ingestion.parsers.tree_sitter_chunker import chunk_code_with_tree_sitter

            tree_chunks = chunk_code_with_tree_sitter(
                parsed.content,
                file_path=parsed.file_path,
                chunk_size=max(chunk_size, 1200),
                chunk_overlap=chunk_overlap,
                base_metadata=base_metadata,
            )
            if tree_chunks:
                return tree_chunks

        return chunk_code(
            parsed.content,
            chunk_size=max(chunk_size, 1200),
            chunk_overlap=chunk_overlap,
            base_metadata=base_metadata,
        )

    if parsed.file_path and Path(parsed.file_path).suffix.lower() in {".md", ".markdown"}:
        return chunk_markdown(
            parsed.content,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            base_metadata=base_metadata,
        )

    if parsed.document_type in {DocumentType.PDF.value, DocumentType.OFFICE.value}:
        return chunk_markdown(
            parsed.content,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            base_metadata=base_metadata,
        )

    return chunk_text(
        parsed.content,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        base_metadata=base_metadata,
    )


def _chunk_image_document(parsed: ParsedDocument, settings) -> list[TextChunk]:
    base_metadata = {
        "document_title": parsed.title,
        "file_path": parsed.file_path,
        "image_path": parsed.file_path,
        "mime_type": parsed.metadata.get("mime_type"),
        "image_width": parsed.metadata.get("image_width"),
        "image_height": parsed.metadata.get("image_height"),
        **parsed.metadata,
    }
    chunks: list[TextChunk] = []
    chunk_index = 0

    ocr_text = str(parsed.metadata.get("ocr_text") or "").strip()
    if ocr_text:
        ocr_chunks = chunk_text(
            ocr_text,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            base_metadata={
                **base_metadata,
                "chunk_kind": "ocr",
                "modality": ChunkModality.OCR.value,
            },
        )
        for item in ocr_chunks:
            item.metadata["chunk_index"] = chunk_index
            chunk_index += 1
        chunks.extend(ocr_chunks)

    vision_text = str(parsed.metadata.get("vision_description") or "").strip()
    if vision_text:
        chunks.append(
            TextChunk(
                content=vision_text,
                metadata={
                    **base_metadata,
                    "chunk_kind": "vision_description",
                    "modality": ChunkModality.IMAGE_DESC.value,
                    "chunk_index": chunk_index,
                },
            )
        )
        chunk_index += 1

    if chunks:
        return chunks

    return chunk_text(
        parsed.content,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        base_metadata={
            **base_metadata,
            "chunk_kind": "fallback",
            "modality": ChunkModality.TEXT.value,
        },
    )


def _chunk_modality_for_item(parsed: ParsedDocument, chunk_data: TextChunk) -> str:
    modality = chunk_data.metadata.get("modality")
    if modality:
        return str(modality)
    return _chunk_modality(parsed.document_type)


def _chunk_modality(document_type: str) -> str:
    if document_type == DocumentType.IMAGE.value:
        return ChunkModality.IMAGE_DESC.value
    if document_type == DocumentType.CODE.value:
        return ChunkModality.CODE.value
    return ChunkModality.TEXT.value
