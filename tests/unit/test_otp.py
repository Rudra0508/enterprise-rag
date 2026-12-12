# tests/unit/test_otp.py
import fakeredis
import pytest

from enterprise_rag.services import otp


@pytest.fixture
def redis():
    return fakeredis.FakeRedis(decode_responses=True)


def test_otp_works_once(redis):
    otp.store_otp(redis, "a@b.com", "123456")
    assert otp.verify_otp(redis, "a@b.com", "123456") is True
    assert otp.verify_otp(redis, "a@b.com", "123456") is False


def test_wrong_otp_rejected(redis):
    otp.store_otp(redis, "a@b.com", "123456")
    assert otp.verify_otp(redis, "a@b.com", "000000") is False


def test_otp_locks_after_too_many_attempts(redis):
    otp.store_otp(redis, "a@b.com", "123456")
    for _ in range(5):
        assert otp.verify_otp(redis, "a@b.com", "000000") is False
    assert otp.verify_otp(redis, "a@b.com", "123456") is False


def test_resend_cooldown(redis):
    assert otp.can_send(redis, "a@b.com") is True
    assert otp.can_send(redis, "a@b.com") is False
