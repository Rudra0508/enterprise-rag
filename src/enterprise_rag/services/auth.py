# src/enterprise_rag/services/auth.py
from datetime import UTC, datetime, timedelta

from fastapi import BackgroundTasks
from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from enterprise_rag.core.config import settings
from enterprise_rag.core.timeutil import as_utc
from enterprise_rag.db.models import User
from enterprise_rag.services import otp as otp_service
from enterprise_rag.services import rate_limit
from enterprise_rag.services.email import send_otp_email


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def issue_otp(redis: Redis, background: BackgroundTasks, email: str) -> None:
    if not otp_service.can_send(redis, email):
        return
    if not rate_limit.is_allowed(redis, f"otp_hour:{email}", settings.otp_max_per_hour, 3600):
        return
    code = otp_service.generate_otp()
    otp_service.store_otp(redis, email, code)
    background.add_task(send_otp_email, email, code)


def is_locked(user: User) -> bool:
    return user.locked_until is not None and as_utc(user.locked_until) > datetime.now(UTC)


def register_failed_login(db: Session, user: User) -> None:
    user.failed_login_count += 1
    if user.failed_login_count >= settings.max_failed_logins:
        user.locked_until = datetime.now(UTC) + timedelta(minutes=settings.lockout_minutes)
        user.failed_login_count = 0
    db.commit()


def register_successful_login(db: Session, user: User) -> None:
    user.failed_login_count = 0
    user.locked_until = None
    db.commit()
