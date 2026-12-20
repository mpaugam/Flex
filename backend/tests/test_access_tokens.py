"""Personal access tokens: created by a signed-in user, shown once, stored hashed, scoped,
refused everywhere they were not explicitly allowed."""

import sqlite3
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import db
from app.models import AccessToken, utcnow
from app.ratelimit import access_token_requests
from tests.conftest import register
from tests.images import make_image


def jpeg():
    return ("photo.jpg", make_image(), "image/jpeg")


@pytest.fixture
def alice(client):
    register(client, "alice")
    return client


def make_token(client, scopes=("read",), **extra):
    response = client.post(
        "/api/auth/tokens", json={"name": "assistant", "scopes": list(scopes), **extra}
    )
    assert response.status_code == 201, response.text
    return response.json()


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def anonymous(client: TestClient) -> TestClient:
    """The same app without the session cookie: only the token authenticates."""
    client.cookies.clear()
    return client


def test_token_is_shown_once_and_stored_hashed(alice, data_dir):
    created = make_token(alice, ("read", "measurements:write"), expires_in_days=30)
    token = created["token"]
    assert token.startswith("flexpat_") and len(token) > 40
    assert created["prefix"] == token[:12]
    assert created["scopes"] == ["read", "measurements:write"]
    assert created["expires_at"] is not None

    listed = alice.get("/api/auth/tokens").json()
    assert [t["name"] for t in listed] == ["assistant"]
    assert "token" not in listed[0]

    raw = sqlite3.connect(data_dir / "flex.db").execute("select * from access_tokens").fetchall()
    assert token not in repr(raw)


def test_read_token_reads_the_owner_data_only(alice):
    alice.post("/api/entries", data={"taken_on": "2026-10-01", "weight": "80"})
    token = make_token(alice)["token"]
    # Another account with an entry of its own.
    alice.cookies.clear()
    register(alice, "bob")
    other_entry = alice.post("/api/entries", data={"taken_on": "2026-10-02"}).json()["id"]

    client = anonymous(alice)
    entries = client.get("/api/entries", headers=bearer(token))
    assert entries.status_code == 200
    assert [e["taken_on"] for e in entries.json()] == ["2026-10-01"]
    assert client.get(f"/api/entries/{other_entry}", headers=bearer(token)).status_code == 404
    assert client.get("/api/timeline/slots", headers=bearer(token)).status_code == 200


def test_wrong_scope_is_refused(alice):
    entry = alice.post("/api/entries", data={"taken_on": "2026-10-01"}).json()["id"]
    read_only = make_token(alice, ("read",))["token"]
    write_only = make_token(alice, ("measurements:write",))["token"]
    client = anonymous(alice)

    patch = client.patch(f"/api/entries/{entry}", json={"waist_cm": 80}, headers=bearer(read_only))
    assert patch.status_code == 403
    assert client.get("/api/entries", headers=bearer(write_only)).status_code == 403

    ok = client.patch(f"/api/entries/{entry}", json={"waist_cm": 80}, headers=bearer(write_only))
    assert ok.status_code == 200 and ok.json()["waist_cm"] == 80


def test_write_token_writes_numbers_only(alice):
    entry = alice.post("/api/entries", data={"taken_on": "2026-10-01"}).json()["id"]
    token = make_token(alice, ("read", "measurements:write"))["token"]
    client = anonymous(alice)

    no_photos = client.post("/api/entries", data={"taken_on": "2026-10-05"}, headers=bearer(token))
    assert no_photos.status_code == 201
    with_photo = client.post(
        "/api/entries",
        data={"taken_on": "2026-10-06"},
        files={"front": jpeg()},
        headers=bearer(token),
    )
    assert with_photo.status_code == 403
    date_change = client.patch(
        f"/api/entries/{entry}", json={"taken_on": "2026-09-01"}, headers=bearer(token)
    )
    assert date_change.status_code == 403
    numbers = client.patch(
        f"/api/entries/{entry}",
        json={"weight": 79.5, "unit": "kg", "body_fat_pct": 15, "phase": "cut", "note": "ok"},
        headers=bearer(token),
    )
    assert numbers.status_code == 200
    assert numbers.json()["weight_kg"] == 79.5


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("delete", "/api/entries/{entry}"),
        ("put", "/api/entries/{entry}/photos/front"),
        ("get", "/api/export"),
        ("get", "/api/auth/me"),
        ("get", "/api/auth/tokens"),
        ("post", "/api/auth/tokens"),
        ("post", "/api/auth/logout-all"),
        ("get", "/api/admin/users"),
        ("get", "/api/shares"),
        ("get", "/api/imports"),
        ("get", "/api/alignment/review"),
    ],
)
def test_token_cannot_reach_other_endpoints(alice, method, path):
    entry = alice.post("/api/entries", data={"taken_on": "2026-10-01"}).json()["id"]
    token = make_token(alice, ("read", "measurements:write"))["token"]
    client = anonymous(alice)
    response = client.request(method, path.format(entry=entry), headers=bearer(token))
    assert response.status_code == 403
    # Nothing was deleted on the way.
    alice_again = client.get("/api/entries", headers=bearer(token)).json()
    assert len(alice_again) == 1


def test_revoked_and_expired_tokens_are_refused(alice):
    created = make_token(alice)
    expiring = make_token(alice)
    assert alice.delete(f"/api/auth/tokens/{created['id']}").status_code == 204
    with db.get_sessionmaker()() as session:
        row = session.get(AccessToken, expiring["id"])
        row.expires_at = utcnow() - timedelta(seconds=1)
        session.commit()

    client = anonymous(alice)
    assert client.get("/api/entries", headers=bearer(created["token"])).status_code == 401
    assert client.get("/api/entries", headers=bearer(expiring["token"])).status_code == 401
    assert client.get("/api/entries", headers=bearer("flexpat_not-a-token")).status_code == 401


def test_cannot_revoke_another_users_token(alice):
    created = make_token(alice)
    alice.cookies.clear()
    register(alice, "bob")
    assert alice.delete(f"/api/auth/tokens/{created['id']}").status_code == 404


def test_invalid_tokens_are_rate_limited(alice):
    client = anonymous(alice)
    codes = [
        client.get("/api/entries", headers=bearer(f"flexpat_guess{i}")).status_code
        for i in range(11)
    ]
    assert codes[:10] == [401] * 10
    assert codes[10] == 429


def test_valid_token_requests_are_capped(alice):
    token = make_token(alice)["token"]
    client = anonymous(alice)
    for _ in range(access_token_requests.max_events):
        access_token_requests.hit("1")
    assert client.get("/api/entries", headers=bearer(token)).status_code == 429


def test_last_used_is_recorded_and_no_session_refresh(alice):
    token = make_token(alice)["token"]
    assert alice.get("/api/auth/tokens").json()[0]["last_used_at"] is None
    client = anonymous(alice)
    response = client.get("/api/entries", headers=bearer(token))
    assert "x-flex-token" not in response.headers
    login = client.post("/api/auth/login", json={"username": "alice", "password": "correct horse"})
    assert login.status_code == 200
    assert client.get("/api/auth/tokens").json()[0]["last_used_at"] is not None


def test_scopes_and_names_are_validated(alice):
    bad_scope = alice.post("/api/auth/tokens", json={"name": "x", "scopes": ["admin"]})
    assert bad_scope.status_code == 422
    blank = alice.post("/api/auth/tokens", json={"name": "  ", "scopes": ["read"]})
    assert blank.status_code == 422
    no_scope = alice.post("/api/auth/tokens", json={"name": "x", "scopes": []})
    assert no_scope.status_code == 422
