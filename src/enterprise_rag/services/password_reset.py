import hashlib
import secrets

from redis import Redis

from enterprise_rag.core.config import settings


def _token_key(token: str) -> str:
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    return f"pwreset:{token_hash}"


def can_request(redis: Redis, email: str) -> bool:
    """Return whether a reset email can be requested outside the cooldown."""
    return bool(
        redis.set(
            f"pwreset_cooldown:{email}",
            "1",
            nx=True,
            ex=settings.reset_cooldown_seconds,
        )
    )


def create_reset_token(redis: Redis, email: str) -> str:
    """Create a random, expiring reset token without storing its raw value."""
    token = secrets.token_urlsafe(32)
    redis.set(
        _token_key(token),
        email,
        ex=settings.reset_token_ttl_seconds,
    )
    return token


def consume_reset_token(redis: Redis, token: str) -> str | None:
    """Return the token's email once, atomically deleting the token."""
    return redis.getdel(_token_key(token))
