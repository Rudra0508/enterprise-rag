# src/enterprise_rag/core/timeutil.py
from datetime import UTC, datetime


def as_utc(value: datetime) -> datetime:
    """Treat a naive datetime (some databases drop the timezone) as UTC."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
