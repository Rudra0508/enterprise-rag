# tests/unit/test_security.py
from enterprise_rag.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hash_roundtrip():
    hashed = hash_password("CorrectHorse123")
    assert hashed != "CorrectHorse123"
    assert verify_password("CorrectHorse123", hashed)
    assert not verify_password("wrong-password", hashed)


def test_access_token_roundtrip():
    token = create_access_token("user-123")
    assert decode_access_token(token)["sub"] == "user-123"
