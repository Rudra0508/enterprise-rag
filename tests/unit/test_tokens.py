# tests/unit/test_tokens.py
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from enterprise_rag.db.models import RefreshToken
from enterprise_rag.services import tokens


def test_rotate_returns_new_token_and_revokes_old(db_session):
    user_id = uuid.uuid4()
    old = tokens.create_refresh_token(db_session, user_id)

    result = tokens.rotate_refresh_token(db_session, old)
    assert result is not None
    returned_user, new = result
    assert returned_user == user_id
    assert new != old


def test_reusing_a_rotated_token_revokes_every_session(db_session):
    user_id = uuid.uuid4()
    old = tokens.create_refresh_token(db_session, user_id)
    _, new = tokens.rotate_refresh_token(db_session, old)

    assert tokens.rotate_refresh_token(db_session, old) is None  # replay -> rejected
    assert tokens.rotate_refresh_token(db_session, new) is None  # new one is killed too


def test_revoked_token_cannot_be_used(db_session):
    user_id = uuid.uuid4()
    raw = tokens.create_refresh_token(db_session, user_id)
    tokens.revoke_refresh_token(db_session, raw)
    assert tokens.rotate_refresh_token(db_session, raw) is None


def test_expired_token_rejected(db_session):
    user_id = uuid.uuid4()
    raw = tokens.create_refresh_token(db_session, user_id)
    row = db_session.scalar(select(RefreshToken))
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db_session.commit()
    assert tokens.rotate_refresh_token(db_session, raw) is None


def test_unknown_token_rejected(db_session):
    assert tokens.rotate_refresh_token(db_session, "nope") is None


def test_only_hash_is_stored(db_session):
    raw = tokens.create_refresh_token(db_session, uuid.uuid4())
    row = db_session.scalar(select(RefreshToken))
    assert row.token_hash != raw
    assert row.token_hash == tokens.hash_token(raw)
