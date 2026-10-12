from datetime import date
from pathlib import Path

import pytest

from tests.conftest import register
from tests.images import make_image


def jpeg(**kwargs):
    return ("photo.jpg", make_image(**kwargs), "image/jpeg")


def photo_files(data_dir: Path) -> list[Path]:
    root = data_dir / "photos"
    return sorted(root.rglob("*.jpg")) if root.exists() else []


@pytest.fixture
def alice(client):
    register(client, "alice")
    return client


def create_entry(client, files=None, **data):
    files = files if files is not None else {"front": jpeg()}
    return client.post("/api/entries", data=data, files=files)


def test_create_entry_with_photos(alice, data_dir):
    response = create_entry(
        alice,
        files={"front": jpeg(), "side": jpeg(), "bonus": jpeg()},
        weight="80.5",
        bonus_label="  Flexed   biceps ",
        note="  first one ",
    )
    assert response.status_code == 201, response.text
    entry = response.json()
    assert entry["taken_on"] == "2024-02-11"  # from EXIF
    assert entry["weight_kg"] == 80.5
    assert entry["note"] == "first one"
    assert [p["slot"] for p in entry["photos"]] == ["front", "side", "bonus"]
    bonus = entry["photos"][2]
    assert bonus["bonus_label"] == "Flexed biceps"
    assert bonus["align_status"] == "pending"
    assert bonus["aspect"] == pytest.approx(600 / 800)
    assert len(photo_files(data_dir)) == 9  # 3 photos x 3 variants


def test_taken_on_explicit_or_today(alice):
    explicit = create_entry(alice, taken_on="2023-05-01").json()
    assert explicit["taken_on"] == "2023-05-01"
    no_exif = create_entry(alice, files={"front": jpeg(taken=None)}).json()
    assert no_exif["taken_on"] == date.today().isoformat()


def test_entry_without_photos(alice):
    response = create_entry(alice, files={}, weight="70", taken_on="2024-01-01")
    assert response.status_code == 201
    assert response.json()["photos"] == []


def test_weight_in_pounds_is_stored_in_kg(alice):
    entry = create_entry(alice, weight="176.37", unit="lb").json()
    assert entry["weight_kg"] == pytest.approx(80.0, abs=0.01)

    alice.patch("/api/auth/me", json={"weight_unit": "lb"})
    entry = create_entry(alice, weight="220.462262185").json()
    assert entry["weight_kg"] == pytest.approx(100.0)


def test_invalid_photo_creates_nothing(alice, data_dir):
    response = create_entry(
        alice, files={"front": jpeg(), "back": ("x.jpg", b"not an image", "image/jpeg")}
    )
    assert response.status_code == 422
    assert "back photo" in response.json()["detail"]
    assert alice.get("/api/entries").json() == []
    assert photo_files(data_dir) == []


def test_upload_size_limit(data_dir, monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import create_app
    from tests.conftest import run_migrations

    get_settings.cache_clear()
    run_migrations()
    with TestClient(create_app()) as client:
        register(client, "alice")
        big = ("big.jpg", b"\xff" * (1024 * 1024 + 1), "image/jpeg")
        assert create_entry(client, files={"front": big}).status_code == 413


def test_serve_image_variants(alice):
    photo = create_entry(alice).json()["photos"][0]
    for size in ("thumb", "display", "full"):
        response = alice.get(photo["urls"][size])
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/jpeg"
        assert "immutable" in response.headers["cache-control"]
        assert "private" in response.headers["cache-control"]
    assert alice.get(f"/api/photos/{photo['id']}/img?size=huge").status_code == 422


def test_other_users_cannot_see_or_touch_anything(client):
    register(client, "alice")
    entry = create_entry(client).json()
    photo = entry["photos"][0]

    client.cookies.clear()
    register(client, "mallory")
    assert client.get("/api/entries").json() == []
    assert client.get(f"/api/entries/{entry['id']}").status_code == 404
    assert client.get(photo["urls"]["full"]).status_code == 404
    assert client.patch(f"/api/entries/{entry['id']}", json={"weight": 1}).status_code == 404
    assert client.delete(f"/api/entries/{entry['id']}").status_code == 404
    assert client.delete(f"/api/photos/{photo['id']}").status_code == 404
    put = client.put(f"/api/entries/{entry['id']}/photos/back", files={"file": jpeg()})
    assert put.status_code == 404


def test_images_require_login(alice):
    photo = create_entry(alice).json()["photos"][0]
    alice.cookies.clear()
    assert alice.get(photo["urls"]["thumb"]).status_code == 401


def test_patch_entry(alice):
    entry = create_entry(alice, weight="80").json()
    response = alice.patch(
        f"/api/entries/{entry['id']}",
        json={"taken_on": "2024-03-01", "body_fat_pct": 18.5, "note": "after holidays"},
    )
    body = response.json()
    assert (body["taken_on"], body["body_fat_pct"], body["note"]) == (
        "2024-03-01",
        18.5,
        "after holidays",
    )
    assert body["weight_kg"] == 80  # untouched

    cleared = alice.patch(f"/api/entries/{entry['id']}", json={"weight": None}).json()
    assert cleared["weight_kg"] is None
    bad = alice.patch(f"/api/entries/{entry['id']}", json={"taken_on": None})
    assert bad.status_code == 422


def test_add_and_replace_slot_photo(alice, data_dir):
    entry = create_entry(alice).json()
    added = alice.put(f"/api/entries/{entry['id']}/photos/back", files={"file": jpeg()})
    assert added.status_code == 200
    assert len(photo_files(data_dir)) == 6

    old = added.json()
    replaced = alice.put(
        f"/api/entries/{entry['id']}/photos/back", files={"file": jpeg(width=500, height=900)}
    ).json()
    assert replaced["id"] == old["id"]
    assert replaced["urls"]["full"] != old["urls"]["full"]  # new file id, cache busted
    assert (replaced["width"], replaced["height"]) == (500, 900)
    assert len(photo_files(data_dir)) == 6  # old files deleted
    assert alice.get(old["urls"]["full"]).status_code == 200  # same photo id still served

    slots = [p["slot"] for p in alice.get(f"/api/entries/{entry['id']}").json()["photos"]]
    assert slots == ["front", "back"]


def test_replace_bonus_label(alice):
    entry = create_entry(alice, files={"bonus": jpeg()}, bonus_label="Biceps").json()
    url = f"/api/entries/{entry['id']}/photos/bonus"
    photo = alice.put(url, files={"file": jpeg()}, data={"bonus_label": "Back double"}).json()
    assert photo["bonus_label"] == "Back double"


def test_delete_photo_removes_files(alice, data_dir):
    entry = create_entry(alice, files={"front": jpeg(), "back": jpeg()}).json()
    front = entry["photos"][0]
    assert alice.delete(f"/api/photos/{front['id']}").status_code == 204
    assert len(photo_files(data_dir)) == 3
    assert [p["slot"] for p in alice.get(f"/api/entries/{entry['id']}").json()["photos"]] == [
        "back"
    ]


def test_delete_entry_removes_photos_and_files(alice, data_dir):
    entry = create_entry(alice, files={"front": jpeg(), "back": jpeg()}).json()
    assert alice.delete(f"/api/entries/{entry['id']}").status_code == 204
    assert photo_files(data_dir) == []
    assert alice.get(entry["photos"][0]["urls"]["thumb"]).status_code == 404


def test_admin_deleting_user_removes_their_files(client, data_dir):
    register(client, "admin")
    admin_cookies = dict(client.cookies)
    client.cookies.clear()
    bob = register(client, "bob").json()["user"]
    create_entry(client)
    assert len(photo_files(data_dir)) == 3

    client.cookies.clear()
    client.cookies.update(admin_cookies)
    assert client.delete(f"/api/admin/users/{bob['id']}").status_code == 204
    assert photo_files(data_dir) == []


def test_entries_are_sorted_by_date(alice):
    create_entry(alice, taken_on="2025-01-01")
    create_entry(alice, taken_on="2023-01-01")
    dates = [e["taken_on"] for e in alice.get("/api/entries").json()]
    assert dates == ["2023-01-01", "2025-01-01"]


def test_exif_endpoint(alice, data_dir):
    response = alice.post("/api/exif", files={"file": jpeg()})
    assert response.json() == {"taken_at": "2024-02-11T09:32:26", "taken_on": "2024-02-11"}
    none = alice.post("/api/exif", files={"file": jpeg(taken=None)}).json()
    assert none == {"taken_at": None, "taken_on": None}
    bad = alice.post("/api/exif", files={"file": ("x.jpg", b"nope", "image/jpeg")})
    assert bad.status_code == 422
    assert photo_files(data_dir) == []  # nothing stored
