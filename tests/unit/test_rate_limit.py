# tests/unit/test_rate_limit.py
import fakeredis
import pytest

from enterprise_rag.services import rate_limit


@pytest.fixture
def redis():
    return fakeredis.FakeRedis(decode_responses=True)


def test_blocks_after_limit(redis):
    for _ in range(3):
        assert rate_limit.is_allowed(redis, "k", 3, 60) is True
    assert rate_limit.is_allowed(redis, "k", 3, 60) is False


def test_keys_are_independent(redis):
    for _ in range(3):
        rate_limit.is_allowed(redis, "a", 3, 60)
    assert rate_limit.is_allowed(redis, "a", 3, 60) is False
    assert rate_limit.is_allowed(redis, "b", 3, 60) is True


def test_window_expiry_is_set(redis):
    rate_limit.is_allowed(redis, "k", 3, 60)
    assert 0 < redis.ttl("rl:k") <= 60
