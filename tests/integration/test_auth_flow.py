# tests/integration/test_auth_flow.py
EMAIL = "student@example.com"
PASSWORD = "Tr1cky-Horse-Battery"
BASE = "/api/v1"


def register_and_verify(client, outbox, email=EMAIL, password=PASSWORD):
    r = client.post(
        f"{BASE}/auth/signup",
        json={"email": email, "password": password, "display_name": "Student"},
    )
    assert r.status_code == 202
    _, code = outbox["otp"][-1]
    r = client.post(f"{BASE}/auth/verify-email", json={"email": email, "otp": code})
    assert r.status_code == 200


def login(client, email=EMAIL, password=PASSWORD):
    return client.post(f"{BASE}/auth/login", json={"email": email, "password": password})


def test_full_session_flow(client, outbox):
    register_and_verify(client, outbox)

    r = login(client)
    assert r.status_code == 200
    access = r.json()["access_token"]
    assert "refresh_token" in client.cookies

    me = client.get(f"{BASE}/users/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200
    assert me.json()["email"] == EMAIL
    assert "password" not in me.text

    first_cookie = client.cookies.get("refresh_token")
    r = client.post(f"{BASE}/auth/refresh")
    assert r.status_code == 200
    assert client.cookies.get("refresh_token") != first_cookie  # rotated

    r = client.post(f"{BASE}/auth/logout")
    assert r.status_code == 200
    r = client.post(f"{BASE}/auth/refresh")
    assert r.status_code == 401


def test_me_requires_login(client):
    assert client.get(f"{BASE}/users/me").status_code == 401
    bad = {"Authorization": "Bearer not-a-real-token"}
    assert client.get(f"{BASE}/users/me", headers=bad).status_code == 401


def test_login_blocked_until_email_verified(client, outbox):
    client.post(
        f"{BASE}/auth/signup",
        json={"email": EMAIL, "password": PASSWORD, "display_name": "Student"},
    )
    assert login(client).status_code == 403


def test_signup_reply_does_not_reveal_existing_email(client, outbox):
    register_and_verify(client, outbox)
    again = client.post(
        f"{BASE}/auth/signup",
        json={"email": EMAIL, "password": PASSWORD, "display_name": "Student"},
    )
    fresh = client.post(
        f"{BASE}/auth/signup",
        json={"email": "new@example.com", "password": PASSWORD, "display_name": "New"},
    )
    assert again.status_code == fresh.status_code == 202
    assert again.json() == fresh.json()


def test_weak_password_rejected_at_signup(client):
    r = client.post(
        f"{BASE}/auth/signup",
        json={"email": EMAIL, "password": "password123", "display_name": "Student"},
    )
    assert r.status_code == 422


def test_account_locks_after_repeated_wrong_passwords(client, outbox):
    register_and_verify(client, outbox)
    for _ in range(5):
        assert login(client, password="wrong-password-1").status_code == 401
    # even the correct password is refused while locked
    assert login(client).status_code == 429


def test_login_error_is_identical_for_unknown_email_and_wrong_password(client, outbox):
    register_and_verify(client, outbox)
    unknown = login(client, email="nobody@example.com")
    wrong = login(client, password="wrong-password-1")
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()


def test_password_reset_flow(client, outbox):
    register_and_verify(client, outbox)
    assert login(client).status_code == 200  # creates a session

    r = client.post(f"{BASE}/auth/forgot-password", json={"email": EMAIL})
    assert r.status_code == 202
    _, token = outbox["reset"][-1]

    new_password = "An0ther-Str0ng-Phrase"
    r = client.post(
        f"{BASE}/auth/reset-password", json={"token": token, "new_password": new_password}
    )
    assert r.status_code == 200

    assert login(client).status_code == 401  # old password no longer works
    assert login(client, password=new_password).status_code == 200

    # the token is single use
    r = client.post(
        f"{BASE}/auth/reset-password", json={"token": token, "new_password": "Y3t-Another-Phrase"}
    )
    assert r.status_code == 400


def test_forgot_password_does_not_reveal_unknown_email(client, outbox):
    r = client.post(f"{BASE}/auth/forgot-password", json={"email": "ghost@example.com"})
    assert r.status_code == 202
    assert outbox["reset"] == []


def test_weak_reset_password_does_not_burn_token(client, outbox):
    register_and_verify(client, outbox)
    client.post(f"{BASE}/auth/forgot-password", json={"email": EMAIL})
    _, token = outbox["reset"][-1]

    weak = client.post(
        f"{BASE}/auth/reset-password", json={"token": token, "new_password": "password123"}
    )
    assert weak.status_code == 422
    good = client.post(
        f"{BASE}/auth/reset-password", json={"token": token, "new_password": "Str0ng-N3w-Phrase"}
    )
    assert good.status_code == 200


def test_login_is_rate_limited_per_ip(client):
    codes = [login(client, email="x@example.com").status_code for _ in range(12)]
    assert codes[:10] == [401] * 10
    assert 429 in codes[10:]
