"""ZIP import: upload, background processing, sorting by the user, commit into entries."""

import io
import zipfile
from pathlib import Path

import pytest

from app.alignment.geometry import Similarity
from tests.conftest import register
from tests.images import make_image
from tests.test_detection_flow import FakeDetector


def make_zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buffer.getvalue()


def photo(day: str | None) -> bytes:
    return make_image(taken=f"{day.replace('-', ':')} 09:00:00" if day else None)


def upload(client, files: dict[str, bytes]):
    archive = make_zip(files)
    return client.post("/api/imports", files={"file": ("photos.zip", archive, "application/zip")})


def photo_files(data_dir: Path) -> int:
    root = data_dir / "photos"
    return len(list(root.rglob("*.jpg"))) if root.exists() else 0


@pytest.fixture
def alice(client):
    register(client)
    return client


def test_upload_processes_photos_and_ignores_junk(alice, data_dir):
    response = upload(
        alice,
        {
            "session/IMG_2.jpg": photo("2024-03-01"),
            "session/IMG_10.jpg": photo("2024-03-01"),
            "session/notes.txt": b"hello",
            "__MACOSX/session/._IMG_2.jpg": b"junk",
            "session/.DS_Store": b"junk",
            "session/broken.jpg": b"not an image",
        },
    )
    assert response.status_code == 201, response.text
    created = response.json()
    # Natural order: IMG_2 before IMG_10. Junk and non-images are not listed.
    assert [i["name"] for i in created["items"]] == ["broken.jpg", "IMG_2.jpg", "IMG_10.jpg"]

    batch = alice.get(f"/api/imports/{created['batch']}").json()
    assert batch["done"] is True
    by_name = {i["name"]: i for i in batch["items"]}
    assert by_name["broken.jpg"]["status"] == "failed"
    assert by_name["IMG_2.jpg"]["status"] == "ready"
    assert by_name["IMG_2.jpg"]["taken_on"] == "2024-03-01"
    assert alice.get(by_name["IMG_2.jpg"]["urls"]["display"]).status_code == 200
    assert photo_files(data_dir) == 6  # 2 photos x 3 variants
    assert alice.get("/api/imports").json()[0]["ready"] == 2


def test_commit_groups_photos_by_date(alice, data_dir):
    batch = upload(
        alice,
        {
            "a.jpg": photo("2024-03-01"),
            "b.jpg": photo("2024-03-01"),
            "c.jpg": photo("2024-04-01"),
            "d.jpg": photo("2024-04-01"),
        },
    ).json()
    ids = {i["name"]: i["id"] for i in batch["items"]}
    response = alice.post(
        f"/api/imports/{batch['batch']}/commit",
        json={
            "assignments": [
                {"id": ids["a.jpg"], "slot": "front"},
                {"id": ids["b.jpg"], "slot": "bonus", "bonus_label": "Flexed biceps"},
                {"id": ids["c.jpg"], "slot": "side"},
                {"id": ids["d.jpg"], "slot": None},
            ]
        },
    )
    assert response.json() == {
        "created_entries": 2,
        "updated_entries": 0,
        "photos": 3,
        "skipped": 1,
        "conflicts": [],
    }
    entries = alice.get("/api/entries").json()
    assert [(e["taken_on"], [p["slot"] for p in e["photos"]]) for e in entries] == [
        ("2024-03-01", ["front", "bonus"]),
        ("2024-04-01", ["side"]),
    ]
    assert entries[0]["photos"][1]["bonus_label"] == "Flexed biceps"
    assert photo_files(data_dir) == 9  # the skipped photo's files are gone
    # Everything was sorted: the import is finished.
    assert alice.get(f"/api/imports/{batch['batch']}").status_code == 404


def test_conflicts_stay_in_the_import(alice):
    alice.post(
        "/api/entries",
        data={"taken_on": "2024-03-01"},
        files={"front": ("p.jpg", make_image(), "image/jpeg")},
    )
    batch = upload(
        alice,
        {"a.jpg": photo("2024-03-01"), "b.jpg": photo("2024-05-01"), "c.jpg": photo("2024-05-01")},
    ).json()
    ids = {i["name"]: i["id"] for i in batch["items"]}
    result = alice.post(
        f"/api/imports/{batch['batch']}/commit",
        json={
            "assignments": [
                {"id": ids["a.jpg"], "slot": "front"},  # taken by the existing entry
                {"id": ids["b.jpg"], "slot": "back"},
                {"id": ids["c.jpg"], "slot": "back"},  # same slot, same day
            ]
        },
    ).json()
    assert result["photos"] == 1
    assert sorted(c["name"] for c in result["conflicts"]) == ["a.jpg", "c.jpg"]
    assert {c["reason"] for c in result["conflicts"]} == {"slot already used that day"}
    left = alice.get(f"/api/imports/{batch['batch']}").json()["items"]
    assert sorted(i["name"] for i in left) == ["a.jpg", "c.jpg"]

    # Fix one by choosing another slot: it joins the existing entry.
    again = alice.post(
        f"/api/imports/{batch['batch']}/commit",
        json={"assignments": [{"id": ids["a.jpg"], "slot": "side"}]},
    ).json()
    assert (again["photos"], again["updated_entries"]) == (1, 1)


def test_photo_without_date_needs_one(alice):
    batch = upload(alice, {"nodate.jpg": photo(None)}).json()
    item = batch["items"][0]["id"]
    url = f"/api/imports/{batch['batch']}/commit"
    result = alice.post(url, json={"assignments": [{"id": item, "slot": "front"}]}).json()
    assert result["conflicts"][0]["reason"] == "no date"
    result = alice.post(
        url, json={"assignments": [{"id": item, "slot": "front", "taken_on": "2023-01-02"}]}
    ).json()
    assert result["photos"] == 1
    assert alice.get("/api/entries").json()[0]["taken_on"] == "2023-01-02"


def test_an_id_sent_twice_is_handled_once(alice, data_dir):
    batch = upload(alice, {"a.jpg": photo("2024-03-01")}).json()
    item = batch["items"][0]["id"]
    response = alice.post(
        f"/api/imports/{batch['batch']}/commit",
        json={"assignments": [{"id": item, "slot": "front"}, {"id": item, "slot": None}]},
    )
    assert response.json()["photos"] == 1
    assert response.json()["skipped"] == 0
    front = alice.get("/api/entries").json()[0]["photos"][0]
    assert alice.get(front["urls"]["full"]).status_code == 200  # its files were kept
    assert photo_files(data_dir) == 3


def test_discard_during_processing_leaves_no_files(alice, data_dir, monkeypatch):
    """The user discards an import while the background task is still processing it."""
    from app import import_service

    monkeypatch.setattr(import_service, "process_batch_task", lambda *args: None)
    batch = upload(alice, {"a.jpg": photo("2024-03-01"), "b.jpg": photo("2024-03-02")}).json()
    monkeypatch.undo()

    process_item = import_service._process_item

    def process_then_discard(db, item, data):
        process_item(db, item, data)
        assert alice.delete(f"/api/imports/{batch['batch']}").status_code == 204

    monkeypatch.setattr(import_service, "_process_item", process_then_discard)
    import_service.process_batch_task(batch["batch"], 1)
    assert photo_files(data_dir) == 0
    assert alice.get("/api/imports").json() == []


def test_discard_deletes_everything(alice, data_dir):
    batch = upload(alice, {"a.jpg": photo("2024-03-01")}).json()
    assert photo_files(data_dir) == 3
    assert alice.delete(f"/api/imports/{batch['batch']}").status_code == 204
    assert photo_files(data_dir) == 0
    assert alice.get("/api/imports").json() == []


def test_zip_bomb_member_is_refused(alice):
    batch = upload(alice, {"huge.jpg": b"\0" * (5 * 1024 * 1024)}).json()
    item = batch["items"][0]
    assert item["status"] == "failed"
    assert item["error"] == "Suspicious compression"


def test_invalid_archives(alice):
    bad = alice.post("/api/imports", files={"file": ("x.zip", b"not a zip", "application/zip")})
    assert bad.status_code == 422
    empty = upload(alice, {"readme.txt": b"no photos"})
    assert empty.status_code == 422
    assert empty.json()["detail"] == "No photos found in the archive"


def test_file_count_limit(data_dir, monkeypatch):
    monkeypatch.setenv("MAX_IMPORT_FILES", "2")
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import create_app
    from tests.conftest import run_migrations

    get_settings.cache_clear()
    run_migrations()
    with TestClient(create_app()) as client:
        register(client)
        response = upload(client, {f"{i}.jpg": photo("2024-01-01") for i in range(3)})
        assert response.status_code == 422


def test_imports_are_private(client):
    register(client, "alice")
    batch = upload(client, {"a.jpg": photo("2024-03-01")}).json()
    item = client.get(f"/api/imports/{batch['batch']}").json()["items"][0]
    client.cookies.clear()
    register(client, "mallory")
    assert client.get(f"/api/imports/{batch['batch']}").status_code == 404
    assert client.get(item["urls"]["display"]).status_code == 404
    assert client.delete(f"/api/imports/{batch['batch']}").status_code == 404
    commit = client.post(
        f"/api/imports/{batch['batch']}/commit",
        json={"assignments": [{"id": item["id"], "slot": "front"}]},
    )
    assert commit.status_code == 404
    assert client.get("/api/imports").json() == []


def test_landmarks_detected_at_import_are_reused(alice, monkeypatch):
    from app import alignment_service

    detector = FakeDetector([Similarity(), Similarity(1.05, 0, 0, 0)])
    monkeypatch.setattr(alignment_service, "get_detector", lambda: detector)
    batch = upload(alice, {"a.jpg": photo("2024-03-01"), "b.jpg": photo("2024-04-01")}).json()
    monkeypatch.setattr(alignment_service, "get_detector", lambda: None)  # no second detection
    alice.post(
        f"/api/imports/{batch['batch']}/commit",
        json={"assignments": [{"id": i["id"], "slot": "front"} for i in batch["items"]]},
    )
    items = alice.get("/api/timeline", params={"slot": "front"}).json()["items"]
    assert [i["align_status"] for i in items] == ["good", "good"]
    assert items[1]["matrix"][0] == pytest.approx(1 / 1.05, abs=1e-4)
