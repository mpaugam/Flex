import time

import pytest

from app.alignment.geometry import Similarity
from tests.conftest import register
from tests.test_detection_flow import FakeDetector
from tests.test_reminders_exports import textured_jpeg


@pytest.fixture
def fake(monkeypatch):
    from app import alignment_service

    def install(*transforms):
        detector = FakeDetector(transforms)
        monkeypatch.setattr(alignment_service, "get_detector", lambda: detector)

    return install


@pytest.fixture
def shares_on(data_dir, monkeypatch):
    monkeypatch.setenv("SHARE_LINKS_ENABLED", "true")
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import create_app
    from app.routers.shares import public_hits
    from tests.conftest import run_migrations

    get_settings.cache_clear()
    public_hits.reset()
    run_migrations()
    with TestClient(create_app()) as client:
        register(client)
        yield client


def two_photos(client):
    a = client.post(
        "/api/entries", data={"taken_on": "2024-01-01"}, files={"front": textured_jpeg()}
    ).json()
    b = client.post(
        "/api/entries", data={"taken_on": "2024-03-01"}, files={"front": textured_jpeg()}
    ).json()
    return a, b


def test_disabled_by_default(client):
    register(client)
    assert client.get("/api/shares").status_code == 404
    assert client.get("/api/public/shares/whatever").status_code == 404


def test_compare_share_lifecycle(shares_on, fake):
    client = shares_on
    fake(Similarity(), Similarity(1.03, 0, 0, 0))
    a, b = two_photos(client)
    created = client.post(
        "/api/shares",
        json={
            "kind": "compare",
            "a": a["photos"][0]["id"],
            "b": b["photos"][0]["id"],
            "expires_days": 7,
        },
    )
    assert created.status_code == 201, created.text
    link = created.json()
    token = link["url"].split("/s/")[1]
    assert len(token) >= 40
    assert link["blur_face"] is True  # default

    client.cookies.clear()  # the public side needs no account
    info = client.get(f"/api/public/shares/{token}")
    assert info.status_code == 200
    assert info.headers["x-robots-tag"] == "noindex, nofollow"
    assert info.headers["cache-control"] == "no-store"
    body = info.json()
    assert body["dates"] == ["2024-01-01", "2024-03-01"]
    assert "username" not in info.text and "alice" not in info.text
    media = client.get(body["media"])
    assert media.status_code == 200 and media.headers["content-type"] == "image/png"

    client.post("/api/auth/login", json={"username": "alice", "password": "correct horse"})
    assert [s["id"] for s in client.get("/api/shares").json()] == [link["id"]]
    assert client.delete(f"/api/shares/{link['id']}").status_code == 204
    assert client.get(f"/api/public/shares/{token}").status_code == 404
    assert client.get("/api/shares").json() == []


def test_deleting_a_covered_photo_kills_the_link(shares_on, fake):
    client = shares_on
    fake(Similarity(), Similarity())
    a, b = two_photos(client)
    link = client.post(
        "/api/shares",
        json={
            "kind": "compare",
            "a": a["photos"][0]["id"],
            "b": b["photos"][0]["id"],
            "expires_days": 1,
        },
    ).json()
    client.delete(f"/api/entries/{b['id']}")
    token = link["url"].split("/s/")[1]
    assert client.get(f"/api/public/shares/{token}").status_code == 404


def test_replacing_a_covered_photo_kills_the_link(shares_on, fake):
    """The link shows what was shared: a replaced photo must not appear through it."""
    client = shares_on
    fake(Similarity(), Similarity())
    a, b = two_photos(client)
    link = client.post(
        "/api/shares",
        json={
            "kind": "compare",
            "a": a["photos"][0]["id"],
            "b": b["photos"][0]["id"],
            "expires_days": 1,
        },
    ).json()
    token = link["url"].split("/s/")[1]
    assert client.get(f"/api/public/shares/{token}").status_code == 200
    client.put(f"/api/entries/{b['id']}/photos/front", files={"file": textured_jpeg()})
    assert client.get(f"/api/public/shares/{token}").status_code == 404


def test_expired_and_invalid_links(shares_on, fake):
    client = shares_on
    fake(Similarity(), Similarity())
    a, b = two_photos(client)
    ids = {"a": a["photos"][0]["id"], "b": b["photos"][0]["id"]}
    assert (
        client.post("/api/shares", json={"kind": "compare", **ids, "expires_days": 3}).status_code
        == 422
    )
    link = client.post("/api/shares", json={"kind": "compare", **ids, "expires_days": 1}).json()
    from app.db import get_sessionmaker
    from app.models import ShareLink

    with get_sessionmaker()() as db:
        row = db.get(ShareLink, link["id"])
        row.expires_at = row.created_at  # already expired
        db.commit()
    assert client.get(f"/api/public/shares/{link['url'].split('/s/')[1]}").status_code == 404
    assert client.get("/api/public/shares/not-a-token").status_code == 404


def test_blurred_share_refused_without_landmarks(shares_on):
    client = shares_on
    a, b = two_photos(client)  # no detector: no landmarks
    ids = {"a": a["photos"][0]["id"], "b": b["photos"][0]["id"]}
    refused = client.post("/api/shares", json={"kind": "compare", **ids, "expires_days": 1})
    assert refused.status_code == 422
    allowed = client.post(
        "/api/shares", json={"kind": "compare", **ids, "expires_days": 1, "blur_face": False}
    )
    assert allowed.status_code == 201


def test_timelapse_share(shares_on, fake):
    client = shares_on
    fake(Similarity(), Similarity(1.02, 0, 0, 0))
    two_photos(client)
    link = client.post(
        "/api/shares",
        json={"kind": "timelapse", "slot": "front", "format": "gif", "expires_days": 1},
    ).json()
    token = link["url"].split("/s/")[1]
    client.cookies.clear()
    media = f"/api/public/shares/{token}/media"
    for _ in range(100):
        response = client.get(media)
        if response.status_code == 200:
            break
        assert response.status_code == 202
        time.sleep(0.1)
    assert response.headers["content-type"] == "image/gif"


def test_public_rate_limit(shares_on):
    from app.routers.shares import public_hits

    for _ in range(public_hits.max_events):
        client_response = shares_on.get("/api/public/shares/x")
    assert client_response.status_code == 404
    assert shares_on.get("/api/public/shares/x").status_code == 429


def test_cannot_share_someone_elses_photos(shares_on, fake):
    client = shares_on
    fake(Similarity(), Similarity())
    a, b = two_photos(client)
    client.cookies.clear()
    register(client, "mallory")
    response = client.post(
        "/api/shares",
        json={
            "kind": "compare",
            "a": a["photos"][0]["id"],
            "b": b["photos"][0]["id"],
            "expires_days": 1,
        },
    )
    assert response.status_code == 404


def test_old_timelapse_links_keep_their_speed():
    """Links made before seconds per photo stored a frame rate."""
    from app.routers.shares import _seconds

    assert _seconds({"fps": 2}) == 0.5
    assert _seconds({"seconds": 0.8}) == 0.8


def test_shared_image_follows_a_new_date(shares_on, fake):
    """The cached image of a link holds its captions: moving a session to another day
    renders it again instead of serving the old date."""
    client = shares_on
    fake(Similarity(), Similarity(1.03, 0, 0, 0))
    a, b = two_photos(client)
    created = client.post(
        "/api/shares",
        json={
            "kind": "compare",
            "expires_days": 1,
            "blur_face": False,
            "a": a["photos"][0]["id"],
            "b": b["photos"][0]["id"],
        },
    ).json()
    token = created["url"].rsplit("/", 1)[1]
    before = client.get(f"/api/public/shares/{token}/media")
    assert before.status_code == 200
    client.patch(f"/api/entries/{b['id']}", json={"taken_on": "2024-04-15"})
    after = client.get(f"/api/public/shares/{token}/media")
    assert after.status_code == 200
    assert after.content != before.content
