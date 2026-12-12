# tests/unit/test_passwords.py
from enterprise_rag.services.passwords import validate_password_strength


def test_common_password_rejected():
    assert validate_password_strength("Password123") is not None
    assert validate_password_strength("1234567890") is not None


def test_password_equal_to_email_rejected():
    assert validate_password_strength("student@example.com", "student@example.com") is not None


def test_repetitive_password_rejected():
    assert validate_password_strength("aaaaaaaaaaaa") is not None


def test_good_password_accepted():
    assert validate_password_strength("Tr1cky-Horse-Battery") is None
