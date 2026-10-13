"""Sliding sessions, password reset (email and admin link), account deletion, email."""

from datetime import UTC, datetime, timedelta

import jwt

from app import mailer
from app.security import COOKIE_NAME, JWT_ALGORITHM, get_secret_key
from app.session_refresh import EXPIRES_HEADER, TOKEN_HEADER
from tests.conftest import register


def _token(user_id: int, version: int = 0, days_left: float = 30.0) -> str:
    exp = datetime.now(UTC) + timedelta(days=days_left)
    return jwt.encode(
        {"sub": str(user_id), "ver": version, "exp": exp}, get_secret_key(), algorithm=JWT_ALGORITHM
    )


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _login(client, username: str = "alice"):
    client.cookies.clear()
    return client.post("/api/auth/login", json={"username": username, "password": "correct horse"})


def test_fresh_token_is_not_refreshed(client):
    register(client)
    client.cookies.clear()
    response = client.get("/api/auth/me", headers=_bearer(_token(1, days_left=29)))
    assert response.status_code == 200
    assert TOKEN_HEADER not in response.headers


def test_old_bearer_token_gets_a_new_one(client):
    register(client)
    client.cookies.clear()
    response = client.get("/api/auth/me", headers=_bearer(_token(1, days_left=10)))
    assert response.status_code == 200
    fresh = response.headers[TOKEN_HEADER]
    expires = datetime.fromisoformat(response.headers[EXPIRES_HEADER])
    assert expires > datetime.now(UTC) + timedelta(days=29)
    assert client.get("/api/auth/me", headers=_bearer(fresh)).status_code == 200


def test_old_cookie_is_renewed(client):
    register(client)
    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, _token(1, days_left=3))
    response = client.get("/api/entries")
    assert response.status_code == 200
    assert response.headers["set-cookie"].startswith(f"{COOKIE_NAME}=")


def test_revoked_token_is_not_refreshed(client):
    register(client)
    client.cookies.clear()
    response = client.get("/api/auth/me", headers=_bearer(_token(1, version=5, days_left=3)))
    assert response.status_code == 401
    assert TOKEN_HEADER not in response.headers


def test_logout_is_not_undone_by_the_refresh(client):
    register(client)
    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, _token(1, days_left=3))
    response = client.post("/api/auth/logout")
    cookies = response.headers.get_list("set-cookie")
    assert len(cookies) == 1
    assert "Max-Age=0" in cookies[0] or "expires=" in cookies[0].lower()


def test_email_is_saved_lower_case_and_unique(client):
    register(client, "alice")
    saved = client.patch("/api/auth/me", json={"email": "Alice@Example.org"}).json()
    assert saved["email"] == "alice@example.org"
    assert client.patch("/api/auth/me", json={"email": "not an email"}).status_code == 422
    client.cookies.clear()
    register(client, "bob")
    assert client.patch("/api/auth/me", json={"email": "alice@example.org"}).status_code == 409
    # Removing the email turns the email reminders off.
    _login(client, "alice")
    assert client.patch("/api/auth/me", json={"email_reminders": True}).json()["email_reminders"]
    cleared = client.patch("/api/auth/me", json={"email": ""}).json()
    assert cleared["email"] is None
    assert cleared["email_reminders"] is False


def _enable_email(monkeypatch):
    from app import config

    monkeypatch.setenv("SMTP_HOST", "smtp.example.org")
    monkeypatch.setenv("SMTP_FROM", "flex@example.org")
    monkeypatch.setenv("PUBLIC_URL", "https://flex.example.org")
    config.get_settings.cache_clear()
    sent = []
    monkeypatch.setattr(mailer, "send", lambda to, subject, body: sent.append((to, body)))
    return sent


def test_forgot_password_is_404_without_smtp(client):
    assert client.get("/api/auth/config").json()["password_reset_email"] is False
    assert client.post("/api/auth/forgot", json={"login": "alice"}).status_code == 404


def test_reset_by_email_works_once(client, monkeypatch):
    sent = _enable_email(monkeypatch)
    register(client, "alice")
    client.patch("/api/auth/me", json={"email": "alice@example.org"})
    client.cookies.clear()
    assert client.get("/api/auth/config").json()["password_reset_email"] is True

    # Unknown accounts get the same answer, and no mail.
    assert client.post("/api/auth/forgot", json={"login": "nobody"}).status_code == 202
    assert sent == []
    assert client.post("/api/auth/forgot", json={"login": "ALICE@example.org"}).status_code == 202
    assert len(sent) == 1
    assert sent[0][0] == "alice@example.org"
    link = next(w for w in sent[0][1].split() if w.startswith("https://flex.example.org/reset#"))
    token = link.split("#token=")[1]

    reset = client.post("/api/auth/reset", json={"token": token, "new_password": "new password!"})
    assert reset.status_code == 200
    assert reset.json()["user"]["username"] == "alice"
    again = client.post("/api/auth/reset", json={"token": token, "new_password": "another one!"})
    assert again.status_code == 400
    client.cookies.clear()
    login = client.post("/api/auth/login", json={"username": "alice", "password": "new password!"})
    assert login.status_code == 200


def test_reset_requests_are_rate_limited(client, monkeypatch):
    _enable_email(monkeypatch)
    codes = [client.post("/api/auth/forgot", json={"login": "x"}).status_code for _ in range(6)]
    assert codes[:5] == [202] * 5
    assert codes[5] == 429


def test_reset_token_is_not_a_session(client):
    register(client, "alice")
    path = client.post("/api/admin/users/1/reset-link").json()["path"]
    token = path.split("#token=")[1]
    client.cookies.clear()
    assert client.get("/api/auth/me", headers=_bearer(token)).status_code == 401


def test_admin_reset_link_signs_out_old_sessions(client):
    register(client, "alice")
    client.cookies.clear()
    bob_cookie = register(client, "bob").cookies[COOKIE_NAME]
    _login(client, "alice")
    out = client.post("/api/admin/users/2/reset-link").json()
    assert out["path"].startswith("/reset#token=")
    token = out["path"].split("#token=")[1]
    client.cookies.clear()
    body = {"token": token, "new_password": "a new password"}
    assert client.post("/api/auth/reset", json=body).status_code == 200
    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, bob_cookie)
    assert client.get("/api/auth/me").status_code == 401


def test_reset_link_is_admin_only(client):
    register(client, "alice")
    client.cookies.clear()
    register(client, "bob")
    assert client.post("/api/admin/users/1/reset-link").status_code == 403


def test_delete_account_needs_the_password(client):
    register(client, "alice")
    client.cookies.clear()
    register(client, "bob")
    client.post("/api/entries", data={"taken_on": "2026-01-01", "weight_kg": 80})
    assert client.post("/api/auth/me/delete", json={"password": "wrong one"}).status_code == 400
    assert client.post("/api/auth/me/delete", json={"password": "correct horse"}).status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    assert _login(client, "bob").status_code == 401
    assert _login(client, "alice").status_code == 200


def test_admin_leaving_hands_over_to_the_oldest_account(client):
    for name in ("alice", "bob", "carol"):
        client.cookies.clear()
        register(client, name)
    _login(client, "alice")
    assert client.post("/api/auth/me/delete", json={"password": "correct horse"}).status_code == 204
    _login(client, "bob")
    assert client.get("/api/auth/me").json()["is_admin"] is True
    _login(client, "carol")
    assert client.get("/api/auth/me").json()["is_admin"] is False
