import pytest

from tests.conftest import register


@pytest.fixture
def admin_client(client):
    register(client, "admin")
    return client


def test_admin_can_close_registration(admin_client):
    response = admin_client.put("/api/admin/settings", json={"registration_open": False})
    assert response.json() == {"registration_open": False}
    admin_client.cookies.clear()
    assert register(admin_client, "bob").status_code == 403
    assert admin_client.get("/api/auth/config").json()["registration_open"] is False


def test_env_default_closed_but_first_account_still_allowed(data_dir, monkeypatch):
    monkeypatch.setenv("ALLOW_REGISTRATION", "false")
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import create_app
    from tests.conftest import run_migrations

    get_settings.cache_clear()
    run_migrations()
    with TestClient(create_app()) as client:
        assert register(client, "admin").status_code == 201
        client.cookies.clear()
        assert register(client, "bob").status_code == 403


def test_db_setting_wins_over_env_default(data_dir, monkeypatch):
    monkeypatch.setenv("ALLOW_REGISTRATION", "false")
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import create_app
    from tests.conftest import run_migrations

    get_settings.cache_clear()
    run_migrations()
    with TestClient(create_app()) as client:
        register(client, "admin")
        client.put("/api/admin/settings", json={"registration_open": True})
        client.cookies.clear()
        assert register(client, "bob").status_code == 201


def test_non_admin_is_forbidden(admin_client):
    admin_client.cookies.clear()
    register(admin_client, "bob")
    assert admin_client.get("/api/admin/users").status_code == 403
    assert (
        admin_client.put("/api/admin/settings", json={"registration_open": False}).status_code
        == 403
    )


def test_admin_lists_and_deletes_users(admin_client):
    admin_cookies = dict(admin_client.cookies)
    admin_client.cookies.clear()
    bob = register(admin_client, "bob").json()["user"]
    bob_cookies = dict(admin_client.cookies)

    admin_client.cookies.clear()
    admin_client.cookies.update(admin_cookies)
    users = admin_client.get("/api/admin/users").json()
    assert [u["username"] for u in users] == ["admin", "bob"]

    assert admin_client.delete(f"/api/admin/users/{bob['id']}").status_code == 204
    assert admin_client.delete(f"/api/admin/users/{bob['id']}").status_code == 404

    # Bob's session dies with the account.
    admin_client.cookies.clear()
    admin_client.cookies.update(bob_cookies)
    assert admin_client.get("/api/auth/me").status_code == 401


def test_admin_cannot_delete_self(admin_client):
    me = admin_client.get("/api/auth/me").json()
    assert admin_client.delete(f"/api/admin/users/{me['id']}").status_code == 400
