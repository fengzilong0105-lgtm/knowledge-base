import argparse
import logging
import os
import platform
import socket
import sys

from redis import Redis
from rq import Queue, SimpleWorker, Worker

from app.core.config import get_settings
import app.tasks.ingestion  # noqa: F401 — ensure RQ can resolve job target

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if platform.system() == "Windows":
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True

    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def cleanup_stale_worker(redis_conn: Redis, worker_name: str) -> None:
    """Remove ghost worker registration left when a previous process exited abruptly."""
    key = f"rq:worker:{worker_name}"
    if not redis_conn.exists(key):
        return

    raw_pid = redis_conn.hget(key, "pid")
    if raw_pid is None:
        return

    try:
        pid = int(raw_pid)
    except (TypeError, ValueError):
        return

    if _pid_alive(pid):
        logger.error(
            "Worker '%s' is already running (pid=%s). Stop it first or choose another --name.",
            worker_name,
            pid,
        )
        sys.exit(1)

    logger.warning(
        "Removing stale worker registration '%s' (pid=%s no longer running)",
        worker_name,
        pid,
    )
    redis_conn.delete(key)
    redis_conn.srem("rq:workers", worker_name)


def resolve_worker_name(explicit_name: str | None) -> str:
    if explicit_name:
        return explicit_name
    settings = get_settings()
    if settings.worker_name:
        return settings.worker_name
    host = socket.gethostname().split(".")[0][:24]
    return f"kb-worker-{host}-{os.getpid()}"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Knowledge base RQ worker")
    parser.add_argument(
        "--name",
        help="Unique worker name (default: kb-worker-<host>-<pid> or WORKER_NAME from .env)",
    )
    parser.add_argument(
        "--queue",
        dest="queues",
        action="append",
        help="Queue name(s) to listen on (default: RQ_QUEUE_NAME or 'default')",
    )
    parser.add_argument(
        "--burst",
        action="store_true",
        help="Exit after all queued jobs are finished",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    settings = get_settings()
    worker_name = resolve_worker_name(args.name)
    queue_names = args.queues or [settings.rq_queue_name]

    logger.info("Starting knowledge-base worker '%s' (env=%s)", worker_name, settings.app_env)
    logger.info("Redis URL: %s", settings.redis_url)
    logger.info("Queues: %s", ", ".join(queue_names))

    redis_conn = Redis.from_url(settings.redis_url, protocol=2)
    queues = [Queue(name, connection=redis_conn) for name in queue_names]

    try:
        redis_conn.ping()
        logger.info("Connected to Redis, waiting for tasks...")
    except Exception as exc:
        logger.error("Cannot connect to Redis: %s", exc)
        logger.error(
            "Start Redis first (docker compose up redis) or check REDIS_URL in .env"
        )
        sys.exit(1)

    cleanup_stale_worker(redis_conn, worker_name)

    worker_cls = SimpleWorker if platform.system() == "Windows" else Worker
    worker = worker_cls(queues, connection=redis_conn, name=worker_name)
    worker.work(with_scheduler=False, burst=args.burst)


if __name__ == "__main__":
    main()
