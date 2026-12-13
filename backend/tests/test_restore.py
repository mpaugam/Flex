"""Backup ZIP (manifest) and restore into an empty or existing account."""

import io
import json
import time
import zipfile

from app.alignment.geometry import Similarity
from app.db import get_sessionmaker
from app.models import Photo
from tests import test_detection_flow
from tests.conftest import register
from tests.images import make_image

use_detector = test_detection_flow.use_detector  # the fixture


def _jpeg():
    return ("p.jpg", make_image(gps=False), "image/jpeg")


def _wait(client, job_id: str) -> dict:
    for _ in range(200):
        job = client.get(f"/api/imports/restore/{job_id}").json()
        if job["state"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("restore did not finish")


def _restore(client, data: bytes) -> dict:
    response = client.post(
        "/api/imports/restore", files={"file": ("backup.zip", data, "application/zip")}
    )
    assert response.status_code == 202, response.text
    return _wait(client, response.json()["id"])


def _history(client, use_detector):
    use_detector(Similarity(), Similarity(1.02, 0.01, 0.0, 0.01), Similarity(0.98))
    register(client, "alice")
    client.patch("/api/auth/me", json={"weight_unit": "lb", "height_cm": 180})
    for day, weight in (("2026-01-01", "80"), ("2026-02-01", "78.5")):
        client.post(
            "/api/entries",
            data={"taken_on": day, "weight": weight, "unit": "kg"},
            files={"front": _jpeg()},
        )
    entries = client.get("/api/entries").json()
    client.patch(f"/api/entries/{entries[1]['id']}", json={"waist_cm": 84, "phase": "cut"})
    second = entries[1]["photos"][0]["id"]
    client.post(f"/api/photos/{second}/reference")
    client.patch(
        f"/api/photos/{entries[0]['photos'][0]['id']}/adjust",
        json={"dx": 0.01, "dy": 0, "scale": 1.01, "rot": 0.5},
    )
    backup = client.get("/api/export")
    assert backup.status_code == 200
    return backup.content


def test_backup_has_a_manifest(client, use_detector):
    data = _history(client, use_detector)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        manifest = json.loads(archive.read("flex-backup.json"))
        names = archive.namelist()
    assert manifest["format"] == "flex-backup"
    assert manifest["profile"]["weight_unit"] == "lb"
    first, second = manifest["entries"]
    assert first["weight_kg"] == 80 and second["waist_cm"] == 84 and second["phase"] == "cut"
    assert second["photos"][0]["is_reference"] is True
    assert first["photos"][0]["landmarks"]["points"]
    assert first["photos"][0]["adjust"]["against"] == second["photos"][0]["file"]
    assert first["photos"][0]["file"] in names
    assert "entries.csv" in names


def test_restore_into_a_new_account(client, use_detector):
    data = _history(client, use_detector)
    client.cookies.clear()
    register(client, "bob")
    job = _restore(client, data)
    assert job["state"] == "done", job
    assert (job["created_entries"], job["photos"], job["skipped"]) == (2, 2, [])

    me = client.get("/api/auth/me").json()
    assert me["weight_unit"] == "lb" and me["height_cm"] == 180
    entries = client.get("/api/entries").json()
    assert [e["taken_on"] for e in entries] == ["2026-01-01", "2026-02-01"]
    assert entries[0]["weight_kg"] == 80 and entries[1]["phase"] == "cut"
    statuses = {p["align_status"] for e in entries for p in e["photos"]}
    assert "pending" not in statuses  # joints came with the backup, no detection needed
    with get_sessionmaker()() as db:
        first = db.get(Photo, entries[0]["photos"][0]["id"])
        second = db.get(Photo, entries[1]["photos"][0]["id"])
        assert second.is_reference
        assert first.adj_reference_id == second.id and first.adj_scale == 1.01
    # The full size is kept byte for byte.
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        original = archive.read("photos/2026-01-01_front.jpg")
    restored = client.get(entries[0]["photos"][0]["urls"]["full"]).content
    assert restored == original


def test_restore_keeps_joints_corrected_by_hand(client, use_detector):
    """Stored joints have four values (x, y, score, spread): the restore must keep them,
    not drop them and run the detector again, which would lose every manual correction."""
    data_before = _history(client, use_detector)
    photo_id = client.get("/api/entries").json()[0]["photos"][0]["id"]
    put = client.put(f"/api/photos/{photo_id}/landmarks", json={"points": {"nose": [0.5, 0.2]}})
    assert put.status_code == 204
    data = client.get("/api/export").content
    assert data != data_before
    client.cookies.clear()
    register(client, "bob")
    job = _restore(client, data)
    assert job["state"] == "done", job
    first = client.get("/api/entries").json()[0]["photos"][0]["id"]
    with get_sessionmaker()() as db:
        landmarks = db.get(Photo, first).landmarks
    assert landmarks["edited"] == ["nose"]
    assert landmarks["points"]["nose"][:2] == [0.5, 0.2]
    assert all(len(v) == 4 for v in landmarks["points"].values())


def test_restore_twice_changes_nothing(client, use_detector):
    data = _history(client, use_detector)
    job = _restore(client, data)
    assert job["state"] == "done"
    assert job["photos"] == 0 and job["created_entries"] == 0
    assert len(job["skipped"]) == 2
    assert len(client.get("/api/entries").json()) == 2


def test_restore_rejects_other_zips(client):
    register(client, "alice")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("photo.jpg", make_image())
    response = client.post(
        "/api/imports/restore", files={"file": ("x.zip", buffer.getvalue(), "application/zip")}
    )
    assert response.status_code == 422
    assert "not a Flex backup" in response.json()["detail"]
    bad = client.post("/api/imports/restore", files={"file": ("x.zip", b"nope", "application/zip")})
    assert bad.status_code == 422


def test_restore_skips_unsafe_and_bad_items(client):
    register(client, "alice")
    manifest = {
        "format": "flex-backup",
        "version": 1,
        "entries": [
            {"taken_on": "not a date", "photos": []},
            {
                "taken_on": "2026-03-01",
                "weight_kg": 9999,
                "photos": [
                    {"file": "../evil.jpg", "slot": "front"},
                    {"file": "photos/missing.jpg", "slot": "back"},
                    {"file": "photos/a.jpg", "slot": "nope"},
                    {"file": "photos/a.jpg", "slot": "side", "landmarks": {"points": "x"}},
                ],
            },
        ],
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("flex-backup.json", json.dumps(manifest))
        archive.writestr("photos/a.jpg", make_image())
    job = _restore(client, buffer.getvalue())
    assert job["state"] == "done"
    assert job["photos"] == 1 and len(job["skipped"]) == 4
    entry = client.get("/api/entries").json()[0]
    assert entry["weight_kg"] is None  # out of range
    assert [p["slot"] for p in entry["photos"]] == ["side"]


def test_restore_job_is_private(client, use_detector):
    data = _history(client, use_detector)
    job_id = client.post(
        "/api/imports/restore", files={"file": ("b.zip", data, "application/zip")}
    ).json()["id"]
    _wait(client, job_id)
    client.cookies.clear()
    register(client, "mallory")
    assert client.get(f"/api/imports/restore/{job_id}").status_code == 404


def test_restore_keeps_two_entries_on_the_same_day(client):
    register(client, "alice")
    for note in ("morning", "evening"):
        client.post(
            "/api/entries", data={"taken_on": "2026-05-01", "note": note}, files={"front": _jpeg()}
        )
    data = client.get("/api/export").content
    client.cookies.clear()
    register(client, "bob")
    job = _restore(client, data)
    assert (job["created_entries"], job["photos"], job["skipped"]) == (2, 2, [])
    assert [e["note"] for e in client.get("/api/entries").json()] == ["morning", "evening"]
