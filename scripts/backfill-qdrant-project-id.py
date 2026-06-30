#!/usr/bin/env python3
"""Backfill project_id / workspace_id into Qdrant payloads from PostgreSQL."""

from __future__ import annotations

import argparse
import logging
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))
sys.path.insert(0, str(ROOT / "packages" / "shared"))

from qdrant_client.http import models as qmodels
from sqlalchemy import select

from app.db.models.chunk import Chunk
from app.db.models.document import Document
from app.db.models.knowledge_source import KnowledgeSource
from app.db.models.project import Project
from app.db.session import SessionLocal
from kb_shared.config import get_settings
from kb_shared.vectorstore import get_qdrant_store

logger = logging.getLogger(__name__)


def _chunk_rows(db):
    return db.execute(
        select(
            Chunk.qdrant_point_id,
            Chunk.id,
            KnowledgeSource.project_id,
            Project.workspace_id,
        )
        .join(Document, Chunk.document_id == Document.id)
        .join(KnowledgeSource, Document.source_id == KnowledgeSource.id)
        .join(Project, KnowledgeSource.project_id == Project.id)
        .where(Chunk.qdrant_point_id.is_not(None))
        .order_by(Chunk.id)
    ).all()


def _group_point_ids(rows) -> dict[tuple[int, int], list[str]]:
    grouped: dict[tuple[int, int], list[str]] = defaultdict(list)
    for point_id, _chunk_id, project_id, workspace_id in rows:
        if not point_id:
            continue
        grouped[(int(project_id), int(workspace_id))].append(str(point_id))
    return grouped


def _count_missing_project_id(store) -> tuple[int, int]:
    settings = get_settings()
    missing = 0
    total = 0
    offset = None

    while True:
        records, next_offset = store.client.scroll(
            collection_name=store.collection_name,
            limit=256,
            offset=offset,
            with_payload=["project_id", "chunk_id", "source_id"],
            with_vectors=False,
        )
        if not records:
            break
        for point in records:
            total += 1
            payload = point.payload or {}
            if payload.get("project_id") is None:
                missing += 1
        if next_offset is None:
            break
        offset = next_offset

    return total, missing


def backfill(*, dry_run: bool, batch_size: int) -> dict[str, int]:
    settings = get_settings()
    store = get_qdrant_store()
    store.ensure_payload_indexes()

    db = SessionLocal()
    try:
        rows = _chunk_rows(db)
        grouped = _group_point_ids(rows)
        point_total = sum(len(ids) for ids in grouped.values())

        logger.info(
            "Loaded %s chunk rows (%s Qdrant points) from PostgreSQL",
            len(rows),
            point_total,
        )
        logger.info(
            "Target collection: %s @ %s",
            settings.qdrant_collection,
            settings.qdrant_url,
        )

        if dry_run:
            for (project_id, workspace_id), point_ids in sorted(grouped.items()):
                logger.info(
                    "DRY RUN project_id=%s workspace_id=%s points=%s",
                    project_id,
                    workspace_id,
                    len(point_ids),
                )
            qdrant_total, qdrant_missing = _count_missing_project_id(store)
            return {
                "pg_rows": len(rows),
                "pg_points": point_total,
                "qdrant_total": qdrant_total,
                "qdrant_missing_before": qdrant_missing,
                "updated_batches": 0,
                "updated_points": 0,
            }

        updated_batches = 0
        updated_points = 0
        for (project_id, workspace_id), point_ids in grouped.items():
            payload = {
                "project_id": project_id,
                "workspace_id": workspace_id,
            }
            for offset in range(0, len(point_ids), batch_size):
                batch_ids = point_ids[offset : offset + batch_size]
                store.client.set_payload(
                    collection_name=store.collection_name,
                    payload=payload,
                    points=batch_ids,
                    wait=True,
                )
                updated_batches += 1
                updated_points += len(batch_ids)

        qdrant_total, qdrant_missing = _count_missing_project_id(store)
        return {
            "pg_rows": len(rows),
            "pg_points": point_total,
            "updated_batches": updated_batches,
            "updated_points": updated_points,
            "qdrant_total": qdrant_total,
            "qdrant_missing_after": qdrant_missing,
        }
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only report counts, do not write to Qdrant",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
        help="Points per set_payload call (default: 100)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logging",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(message)s",
    )

    stats = backfill(dry_run=args.dry_run, batch_size=max(1, args.batch_size))
    logger.info("Done: %s", stats)

    if not args.dry_run and stats.get("qdrant_missing_after", 0) > 0:
        logger.warning(
            "%s Qdrant points still missing project_id (likely orphaned vectors)",
            stats["qdrant_missing_after"],
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
