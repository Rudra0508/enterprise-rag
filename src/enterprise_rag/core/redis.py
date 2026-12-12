# src/enterprise_rag/core/redis.py
from redis import Redis

from enterprise_rag.core.config import settings

_client = Redis.from_url(settings.redis_url, decode_responses=True)


def get_redis() -> Redis:
    return _client
