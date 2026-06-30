from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Iterator

from redis import Redis
from redis.exceptions import LockError

logger = logging.getLogger(__name__)

LOCK_PREFIX = "kb:ingestion:source:"


@contextmanager
def source_ingestion_lock(
    redis_url: str,
    source_id: int,
    *,
    lock_timeout_seconds: int = 7200,
    blocking_timeout_seconds: int = 10,
) -> Iterator[None]:
    """Ensure only one ingestion runs per knowledge source at a time."""
    conn = Redis.from_url(redis_url, protocol=2)
    lock = conn.lock(
        f"{LOCK_PREFIX}{source_id}",
        timeout=lock_timeout_seconds,
        blocking_timeout=blocking_timeout_seconds,
    )
    acquired = lock.acquire(blocking=True, blocking_timeout=blocking_timeout_seconds)
    if not acquired:
        raise RuntimeError(
            f"Knowledge source {source_id} is already being imported by another worker"
        )
    try:
        yield
    finally:
        try:
            lock.release()
        except LockError:
            logger.warning("Source lock for %s was already released or expired", source_id)
