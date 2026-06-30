from __future__ import annotations

from typing import Any

from redis import Redis
from rq import Queue


def _decode(value: bytes | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _worker_hash_key(name: str) -> str:
    """RQ may store either short names (kb-worker-1) or full keys in rq:workers."""
    if name.startswith("rq:worker:"):
        return name
    return f"rq:worker:{name}"


def _worker_display_name(name: str) -> str:
    prefix = "rq:worker:"
    if name.startswith(prefix):
        return name[len(prefix) :]
    return name


def list_registered_workers(redis_conn: Redis) -> list[dict[str, Any]]:
    raw_names = redis_conn.smembers("rq:workers")
    workers: list[dict[str, Any]] = []
    for raw_name in sorted(raw_names):
        name = _decode(raw_name)
        if not name:
            continue
        info = redis_conn.hgetall(_worker_hash_key(name))
        decoded = {_decode(k): _decode(v) for k, v in info.items()}
        workers.append(
            {
                "name": _worker_display_name(name),
                "state": decoded.get("state"),
                "pid": decoded.get("pid"),
                "hostname": decoded.get("hostname"),
                "queues": decoded.get("queues"),
                "current_job_id": decoded.get("current_job"),
            }
        )
    return workers


def get_queue_stats(redis_url: str, queue_name: str = "default") -> dict[str, Any]:
    try:
        conn = Redis.from_url(redis_url, protocol=2, socket_connect_timeout=2)
        conn.ping()
        queue = Queue(queue_name, connection=conn)
        workers = list_registered_workers(conn)
        return {
            "status": "ok",
            "queue": queue_name,
            "pending_jobs": queue.count,
            "workers_registered": len(workers),
            "workers": workers,
        }
    except Exception as exc:
        return {
            "status": "unavailable",
            "queue": queue_name,
            "detail": str(exc),
            "pending_jobs": 0,
            "workers_registered": 0,
            "workers": [],
        }
