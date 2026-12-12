# src/enterprise_rag/services/passwords.py
# Starter list of very common passwords that pass a 10-character length rule.
# Later you can swap this for a larger list (or the zxcvbn library).
COMMON_PASSWORDS = frozenset(
    {
        "1234567890",
        "0123456789",
        "9876543210",
        "1111111111",
        "0000000000",
        "123456789a",
        "123123123123",
        "qwertyuiop",
        "qwertyuiop1",
        "qwerty1234",
        "qwerty12345",
        "qwerty@123",
        "1q2w3e4r5t",
        "asdfghjkl1",
        "asdfghjkl123",
        "abcdefghij",
        "abc1234567",
        "password12",
        "password123",
        "password1234",
        "password@123",
        "passw0rd123",
        "p@ssw0rd123",
        "iloveyou12",
        "iloveyou123",
        "letmein123",
        "welcome123",
        "welcome1234",
        "admin12345",
        "admin@12345",
        "administrator",
        "changeme123",
        "monkey1234",
        "dragon12345",
        "football123",
        "baseball123",
        "superman123",
        "trustno1234",
    }
)


def validate_password_strength(password: str, email: str | None = None) -> str | None:
    """Return an error message if the password is weak, otherwise None."""
    lowered = password.lower()
    if lowered in COMMON_PASSWORDS:
        return "This password is too common. Please choose a less predictable one."
    if email and lowered == email.strip().lower():
        return "Password must not be the same as your email."
    if len(set(password)) < 5:
        return "Password is too repetitive. Please use a mix of different characters."
    return None
