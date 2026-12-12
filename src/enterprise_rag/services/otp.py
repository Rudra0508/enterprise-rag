# src/enterprise_rag/services/otp.py
import hashlib
import hmac
import secrets

from redis import Redis

from enterprise_rag.core.config import settings


def generate_otp() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def _hash_otp(email: str, otp: str) -> str:
    # HMAC with the secret key: a leaked Redis alone cannot be used to guess codes offline
    message = f"{email}:{otp}".encode()
    return hmac.new(settings.secret_key.encode(), message, hashlib.sha256).hexdigest()


def _key(email: str) -> str:
    return f"otp:{email}"


def can_send(redis: Redis, email: str) -> bool:
    """True only if the resend cooldown has passed."""
    return bool(
        redis.set(f"otp_cooldown:{email}", "1", nx=True, ex=settings.otp_resend_cooldown_seconds)
    )


def store_otp(redis: Redis, email: str, otp: str) -> None:
    key = _key(email)
    pipe = redis.pipeline()
    pipe.delete(key)
    pipe.hset(key, mapping={"hash": _hash_otp(email, otp), "attempts": 0})
    pipe.expire(key, settings.otp_ttl_seconds)
    pipe.execute()


def verify_otp(redis: Redis, email: str, otp: str) -> bool:
    key = _key(email)
    stored = redis.hget(key, "hash")
    if stored is None:
        return False
    attempts = redis.hincrby(key, "attempts", 1)
    if attempts > settings.otp_max_attempts:
        redis.delete(key)
        return False
    if hmac.compare_digest(stored, _hash_otp(email, otp)):
        redis.delete(key)  # single use
        return True
    return False
