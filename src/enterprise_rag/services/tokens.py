# src/enterprise_rag/services/tokens.py
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from enterprise_rag.core.config import settings
from enterprise_rag.core.timeutil import as_utc
from enterprise_rag.db.models import RefreshToken


def hash_token(raw: str) -> str:
    # The raw token is long and random, so a plain SHA-256 is enough here.
    return hashlib.sha256(raw.encode()).hexdigest()


def _add_new_token(db: Session, user_id: uuid.UUID) -> str:
    raw = secrets.token_urlsafe(48)
    db.add(
        RefreshToken(
            user_id=user_id,
            token_hash=hash_token(raw),
            expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
        )
    )
    return raw


def create_refresh_token(db: Session, user_id: uuid.UUID) -> str:
    raw = _add_new_token(db, user_id)
    db.commit()
    return raw


def revoke_all_for_user(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    db.commit()


def rotate_refresh_token(db: Session, raw: str) -> tuple[uuid.UUID, str] | None:
    """Swap a valid refresh token for a new one. Returns (user_id, new_token) or None."""
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
    if row is None:
        return None

    if row.revoked_at is not None:
        # An already-used token came back: it may have been stolen. Kill every session.
        revoke_all_for_user(db, row.user_id)
        return None

    now = datetime.now(UTC)
    if as_utc(row.expires_at) <= now:
        return None

    row.revoked_at = now
    new_raw = _add_new_token(db, row.user_id)
    db.commit()
    return row.user_id, new_raw


def revoke_refresh_token(db: Session, raw: str) -> None:
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
    if row is not None and row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        db.commit()
