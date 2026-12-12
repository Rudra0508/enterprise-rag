# tests/integration/conftest.py
import fakeredis
import pytest
from fastapi.testclient import TestClient

from enterprise_rag.core.redis import get_redis
from enterprise_rag.db.session import get_db
from enterprise_rag.main import app


@pytest.fixture
def outbox(monkeypatch):
    """Captures emails instead of sending them, so tests can read codes and tokens."""
    sent = {"otp": [], "reset": []}
    monkeypatch.setattr(
        "enterprise_rag.services.auth.send_otp_email",
        lambda email, code: sent["otp"].append((email, code)),
    )
    monkeypatch.setattr(
        "enterprise_rag.api.auth.send_reset_email",
        lambda email, token: sent["reset"].append((email, token)),
    )
    return sent


@pytest.fixture
def client(outbox, session_factory):
    fake_redis = fakeredis.FakeRedis(decode_responses=True)

    def override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_redis] = lambda: fake_redis
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
