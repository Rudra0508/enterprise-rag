# scripts/worker.py
"""Run the ingestion worker:  uv run python scripts/worker.py"""

import os

from redis import Redis
from rq import SimpleWorker, Worker
from rq.timeouts import TimerDeathPenalty

from enterprise_rag.core.config import settings
from enterprise_rag.core.queue import QUEUE_NAME


class WindowsWorker(SimpleWorker):
    # Windows has no fork() or SIGALRM, which RQ's default worker needs
    death_penalty_class = TimerDeathPenalty


if __name__ == "__main__":
    worker_class = WindowsWorker if os.name == "nt" else Worker
    worker_class([QUEUE_NAME], connection=Redis.from_url(settings.redis_url)).work()
