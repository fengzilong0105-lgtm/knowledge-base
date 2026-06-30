import logging

from app.ingestion.pipeline import run_ingestion_pipeline

logger = logging.getLogger(__name__)


def run_ingestion_task(task_id: int) -> str:
    """Parse source content, chunk, embed, and index into Qdrant."""
    return run_ingestion_pipeline(task_id)
