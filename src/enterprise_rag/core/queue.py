# src/enterprise_rag/core/queue.py
from collections.abc import Callable
from functools import lru_cache

from redis import Redis
from rq import Queue, Retry

from enterprise_rag.core.config import settings

QUEUE_NAME = "ingestion"


@lru_cache
def _queue() -> Queue:
    # RQ needs its own connection: the shared one decodes replies to text, which breaks RQ
    return Queue(QUEUE_NAME, connection=Redis.from_url(settings.redis_url))


def get_enqueuer() -> Callable[[str], None]:
    def enqueue(document_id: str) -> None:
        _queue().enqueue(
            "enterprise_rag.rag.ingestion.ingest_document",
            document_id,
            job_timeout=settings.ingestion_timeout_seconds,
            retry=Retry(max=2),
        )

    return enqueue
