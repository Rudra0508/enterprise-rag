from redis import Redis


def is_allowed(redis: Redis, key: str, limit: int, window_seconds: int) -> bool:
    """Return whether this request is within the fixed-window limit."""
    redis_key = f"rl:{key}"
    pipeline = redis.pipeline(transaction=True)
    pipeline.incr(redis_key)
    pipeline.expire(redis_key, window_seconds, nx=True)
    count, _ = pipeline.execute()
    return count <= limit
