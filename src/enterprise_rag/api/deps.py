# src/enterprise_rag/api/deps.py
import uuid
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis import Redis
from sqlalchemy.orm import Session

from enterprise_rag.core.redis import get_redis
from enterprise_rag.core.security import decode_access_token
from enterprise_rag.db.models import User
from enterprise_rag.db.session import get_db
from enterprise_rag.services import rate_limit as rate_limit_service

DbSession = Annotated[Session, Depends(get_db)]
RedisClient = Annotated[Redis, Depends(get_redis)]

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Not authenticated.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.PyJWTError:
        raise unauthorized from None
    if payload.get("type") != "access":
        raise unauthorized
    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        raise unauthorized from None

    user = db.get(User, user_id)
    if user is None or not user.email_verified:
        raise unauthorized
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def rate_limit(name: str, limit: int, window_seconds: int = 60):
    """Build a dependency that limits calls per client IP within a time window."""

    def dependency(request: Request, redis: RedisClient) -> None:
        ip = request.client.host if request.client else "unknown"
        if not rate_limit_service.is_allowed(redis, f"{name}:{ip}", limit, window_seconds):
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Too many requests. Please slow down.",
                headers={"Retry-After": str(window_seconds)},
            )

    return dependency
