# src/enterprise_rag/core/security.py
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from enterprise_rag.core.config import settings

_hasher = PasswordHash.recommended()  # Argon2
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _hasher.verify(password, password_hash)


def burn_password_check() -> None:
    """Run a fake check so unknown emails take as long as real ones."""
    _hasher.verify("wrong-password", _DUMMY_HASH)


def create_access_token(user_id: str) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": user_id,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, settings.secret_key, algorithms=["HS256"])
