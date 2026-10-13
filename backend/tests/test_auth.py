from app.security import COOKIE_NAME
from tests.conftest import register


def test_first_account_is_admin_and_second_is_not(client):
    first = register(client, "alice")
    assert first.status_code == 201
    assert first.json()["user"]["is_admin"] is True
    assert first.json()["access_token"] is None  # cookie only for the web app
    assert COOKIE_NAME in first.cookies

    client.cookies.clear()
    second = register(client, "bob")
    assert second.json()["user"]["is_admin"] is False


def test_username_is_case_insensitive_and_unique(client):
    register(client, "Alice")
    response = register(client, "ALICE")
    assert response.status_code == 409


def test_register_validates_input(client):
    assert register(client, "a b", "correct horse").status_code == 422
    assert register(client, "alice", "short").status_code == 422


def test_cookie_session_and_me(client):
    register(client, "alice")
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["username"] == "alice"
    assert me.json()["has_password"] is True


def test_me_requires_auth(client):
    assert client.get("/api/auth/me").status_code == 401


def test_login_returns_bearer_token_on_request(client):
    register(client, "alice")
    client.cookies.clear()
    response = client.post(
        "/api/auth/login",
        json={"username": "Alice", "password": "correct horse", "return_token": True},
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    client.cookies.clear()
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200


def test_wrong_password_and_unknown_user_look_the_same(client):
    register(client, "alice")
    client.cookies.clear()
    wrong = client.post("/api/auth/login", json={"username": "alice", "password": "nope nope"})
    unknown = client.post("/api/auth/login", json={"username": "zed", "password": "nope nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_login_rate_limit(client):
    register(client, "alice")
    client.cookies.clear()
    for _ in range(10):
        client.post("/api/auth/login", json={"username": "alice", "password": "wrong pass"})
    response = client.post(
        "/api/auth/login", json={"username": "alice", "password": "correct horse"}
    )
    assert response.status_code == 429


def test_logout_clears_cookie(client):
    register(client, "alice")
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401


def test_password_change_revokes_other_sessions(client):
    register(client, "alice")
    old = client.post(
        "/api/auth/login",
        json={"username": "alice", "password": "correct horse", "return_token": True},
    ).json()["access_token"]

    response = client.post(
        "/api/auth/password",
        json={"current_password": "correct horse", "new_password": "battery staple"},
    )
    assert response.status_code == 200
    # This session keeps working (new cookie), the old token does not.
    assert client.get("/api/auth/me").status_code == 200
    client.cookies.clear()
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {old}"}).status_code == 401


def test_password_change_checks_current_password(client):
    register(client, "alice")
    response = client.post(
        "/api/auth/password",
        json={"current_password": "wrong pass", "new_password": "battery staple"},
    )
    assert response.status_code == 400


def test_logout_all_revokes_tokens(client):
    register(client, "alice")
    token = client.post(
        "/api/auth/login",
        json={"username": "alice", "password": "correct horse", "return_token": True},
    ).json()["access_token"]
    client.post("/api/auth/logout-all")
    assert (
        client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    )


def test_update_profile(client):
    register(client, "alice")
    response = client.patch(
        "/api/auth/me", json={"weight_unit": "lb", "height_cm": 180, "show_bonus": False}
    )
    assert response.status_code == 200
    body = response.json()
    assert (body["weight_unit"], body["height_cm"], body["show_bonus"]) == ("lb", 180, False)

    cleared = client.patch("/api/auth/me", json={"height_cm": None})
    assert cleared.json()["height_cm"] is None
    assert cleared.json()["weight_unit"] == "lb"


def test_tampered_token_is_rejected(client):
    register(client, "alice")
    token = client.cookies.get(COOKIE_NAME)
    client.cookies.clear()
    bad = token[:-2] + ("AA" if not token.endswith("AA") else "BB")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {bad}"}).status_code == 401


def test_auth_config(client):
    config = client.get("/api/auth/config").json()
    assert config == {
        "registration_open": True,
        "oidc_enabled": False,
        "share_links_enabled": False,
        "password_reset_email": False,
    }


def test_oidc_routes_are_404_when_not_configured(client):
    assert client.get("/api/auth/oidc/login", follow_redirects=False).status_code == 404
