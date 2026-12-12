# tests/conftest.py
import os

# Fixed test settings. Set before the app is imported, so tests never depend on your
# real .env and never need a running database or Redis.
os.environ["SECRET_KEY"] = "test-secret-key-only-for-automated-tests-0123456789"
os.environ["DATABASE_URL"] = "postgresql+psycopg://rag:rag@localhost:5432/rag"
os.environ["REDIS_URL"] = "redis://localhost:6379/0"
os.environ["QDRANT_URL"] = "http://localhost:6333"

import pytest  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from enterprise_rag.db.models import Base  # noqa: E402


@pytest.fixture
def engine():
    """A throwaway in-memory SQLite database with all tables created."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture
def db_session(session_factory):
    db = session_factory()
    yield db
    db.close()
