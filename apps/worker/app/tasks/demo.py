import logging

logger = logging.getLogger(__name__)


def ping(message: str = "pong") -> str:
    """Placeholder task for queue connectivity checks."""
    logger.info("Received demo task: %s", message)
    return message
