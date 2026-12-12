# tests/unit/test_password_reset.py
import fakeredis
import pytest

from enterprise_rag.services import password_reset


@pytest.fixture
def redis():
    return fakeredis.FakeRedis(decode_responses=True)


def test_token_works_once(redis):
    token = password_reset.create_reset_token(redis, "a@b.com")
    assert password_reset.consume_reset_token(redis, token) == "a@b.com"
    assert password_reset.consume_reset_token(redis, token) is None


def test_unknown_token_rejected(redis):
    assert password_reset.consume_reset_token(redis, "not-a-real-token") is None


def test_token_is_not_stored_in_plain_text(redis):
    token = password_reset.create_reset_token(redis, "a@b.com")
    assert all(token not in key for key in redis.keys("*"))


def test_token_has_expiry(redis):
    token = password_reset.create_reset_token(redis, "a@b.com")
    keys = redis.keys("pwreset:*")
    assert len(keys) == 1
    assert redis.ttl(keys[0]) > 0
    assert token


def test_request_cooldown(redis):
    assert password_reset.can_request(redis, "a@b.com") is True
    assert password_reset.can_request(redis, "a@b.com") is False
