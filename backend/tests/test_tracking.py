"""Tape measurements, phases, framing check, capture-hour habit, imports dated by file name,
year in review, contact sheet share links and database snapshots."""

import csv
import io
import zipfile
from datetime import date, datetime

import pytest
from PIL import Image

from app import backup
from app.alignment.framing import framing_hints
from app.alignment.geometry import Similarity
from app.import_service import date_from_name
from app.routers.reminders import usual_hour
from tests.conftest import register
from tests.test_reminders_exports import fake, jpeg, textured_jpeg  # noqa: F401


@pytest.fixture
def alice(client):
    register(client)
    return client


def test_measurements_and_phase(alice):
    entry = alice.post("/api/entries", data={"taken_on": "2024-01-01"}, files={"front": jpeg()})
    entry = entry.json()
    assert entry["waist_cm"] is None and entry["phase"] is None
    patched = alice.patch(
        f"/api/entries/{entry['id']}", json={"waist_cm": 82.5, "arm_cm": 35, "phase": "cut"}
    ).json()
    assert (patched["waist_cm"], patched["arm_cm"], patched["phase"]) == (82.5, 35, "cut")
    cleared = alice.patch(f"/api/entries/{entry['id']}", json={"phase": None}).json()
    assert cleared["phase"] is None and cleared["waist_cm"] == 82.5  # untouched
    assert alice.patch(f"/api/entries/{entry['id']}", json={"phase": "nap"}).status_code == 422
    assert alice.patch(f"/api/entries/{entry['id']}", json={"waist_cm": 2}).status_code == 422

    archive = zipfile.ZipFile(io.BytesIO(alice.get("/api/export").content))
    row = next(csv.DictReader(io.StringIO(archive.read("entries.csv").decode())))
    assert row["waist_cm"] == "82.5" and row["arm_cm"] == "35.0" and row["phase"] == ""


def test_date_from_file_name():
    assert date_from_name("PXL_20231015_140035811.PORTRAIT.jpg").date() == date(2023, 10, 15)
    assert date_from_name("IMG-20240211-WA0003.jpg").date() == date(2024, 2, 11)
    assert date_from_name("2024-02-11/front.jpg").date() == date(2024, 2, 11)
    assert date_from_name("photo 2024_13_01.jpg") is None  # no month 13
    assert date_from_name("scan123456789.jpg") is None


def test_usual_hour():
    def at(hour, minute=0):
        return datetime(2024, 1, 1, hour, minute)

    assert usual_hour([at(9), at(9, 30), at(8, 45), at(10)]) == 9
    assert usual_hour([at(9), at(9)]) is None  # too few
    assert usual_hour([at(7), at(13), at(19), at(22)]) is None  # no habit


def landmarks(shift_x=0.0, top=0.1, bottom=0.92):
    """A standing body in normalized coordinates."""
    mid = 0.5 + shift_x
    points = {
        "head": [mid, top],
        "left_shoulder": [mid + 0.1, 0.25],
        "right_shoulder": [mid - 0.1, 0.25],
        "left_hip": [mid + 0.07, 0.52],
        "right_hip": [mid - 0.07, 0.52],
        "left_ankle": [mid + 0.06, bottom],
        "right_ankle": [mid - 0.06, bottom],
    }
    return {"points": {k: [x, y, 0.9, 0.0] for k, (x, y) in points.items()}}


def test_framing_hints():
    ref = landmarks()
    same = framing_hints(ref, 0.6, [1, 0, 0, 0, 1, 0], ref, 0.6, 0.01)
    assert same == []

    farther = framing_hints(ref, 0.6, [1.25, 0, 0, 0, 1.25, 0], ref, 0.6, 0.0)
    assert [(h.code, h.value) for h in farther] == [("farther", 20)]
    closer = framing_hints(ref, 0.6, [0.8, 0, 0, 0, 0.8, 0], ref, 0.6, 0.0)
    assert closer[0].code == "closer" and closer[0].value == 25

    import math

    c, s = math.cos(math.radians(5)), math.sin(math.radians(5))
    tilted = framing_hints(ref, 0.6, [c, -s, 0, s, c, 0], ref, 0.6, 0.0)
    assert [h.code for h in tilted] == ["tilted"]

    shifted = framing_hints(landmarks(shift_x=-0.15), 0.6, [1, 0, 0, 0, 1, 0], ref, 0.6, 0.0)
    assert [(h.code, h.value) for h in shifted] == [("left", 15)]
    assert framing_hints(landmarks(shift_x=-0.15), 0.6, None, ref, 0.6, 0.0, mirrored=True) == []

    edges = framing_hints(landmarks(top=0.01, bottom=0.995), 0.6, None, ref, 0.6, 0.12)
    assert [h.code for h in edges] == ["proportions", "head_edge", "feet_edge"]


def test_timeline_items_carry_framing(alice, fake):  # noqa: F811
    fake(Similarity(), Similarity(1.3, 0, 0, 0))
    for day in ("2024-01-01", "2024-02-01"):
        alice.post("/api/entries", data={"taken_on": day}, files={"front": textured_jpeg()})
    items = alice.get("/api/timeline", params={"slot": "front"}).json()["items"]
    assert items[0]["framing"] == []  # the reference
    assert "framing" in items[1]


def test_reminder_reports_usual_hour(alice):
    for day in ("2024-01-01", "2024-02-01", "2024-03-01"):
        alice.post("/api/entries", data={"taken_on": day}, files={"front": jpeg()})
    status = alice.get("/api/reminders/status").json()
    assert status["usual_hour"] == 9  # make_image's EXIF time is 09:32


def test_year_in_review(alice, fake):  # noqa: F811
    fake(Similarity(), Similarity(), Similarity())
    for day, weight in (("2025-01-05", "80"), ("2025-06-01", "78"), ("2025-12-01", "76.5")):
        alice.post(
            "/api/entries",
            data={"taken_on": day, "weight": weight},
            files={"front": textured_jpeg()},
        )
    response = alice.get("/api/export/recap.png", params={"year": 2025})
    assert response.status_code == 200
    assert "flex-2025-in-review" in response.headers["content-disposition"]
    image = Image.open(io.BytesIO(response.content))
    assert image.width > image.height * 0.8
    empty = alice.get("/api/export/recap.png", params={"year": 2019})
    assert empty.status_code == 422


def test_contact_sheet_share(data_dir, monkeypatch, fake):  # noqa: F811
    monkeypatch.setenv("SHARE_LINKS_ENABLED", "true")
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import create_app
    from tests.conftest import run_migrations

    get_settings.cache_clear()
    run_migrations()
    with TestClient(create_app()) as client:
        register(client)
        fake(Similarity(), Similarity(), Similarity())
        ids = []
        for day in ("2024-01-01", "2024-02-01", "2024-03-01"):
            entry = client.post(
                "/api/entries", data={"taken_on": day}, files={"front": textured_jpeg()}
            ).json()
            ids.append(entry["photos"][0]["id"])
        link = client.post(
            "/api/shares",
            json={"kind": "compare", "photo_ids": ids[::-1], "expires_days": 1, "blur_face": False},
        ).json()
        assert "contact sheet · 3 photos" in link["summary"]
        token = link["url"].split("/s/")[1]
        public = client.get(f"/api/public/shares/{token}").json()
        assert len(public["dates"]) == 3
        media = client.get(f"/api/public/shares/{token}/media")
        assert media.status_code == 200
        assert Image.open(io.BytesIO(media.content)).width > 1000
        # Rendered once, then served from the cache.
        again = client.get(f"/api/public/shares/{token}/media")
        assert again.content == media.content
        assert len(list((data_dir / "exports").rglob("share-*.png"))) == 1


def test_database_snapshots(alice, data_dir, monkeypatch):
    alice.post("/api/entries", data={"taken_on": "2024-01-01"}, files={"front": jpeg()})
    for day in range(1, 10):
        backup.snapshot(date(2024, 1, day))
    names = [p.name for p in backup.list_backups()]
    assert names[0] == "flex-2024-01-09.db" and len(names) == 7  # BACKUP_KEEP default

    import sqlite3

    copy = sqlite3.connect(backup.list_backups()[0])
    assert copy.execute("select count(*) from entries").fetchone()[0] == 1
    copy.close()

    listed = alice.get("/api/admin/backups").json()  # the first account is the admin
    assert [b["name"] for b in listed] == names

    monkeypatch.setenv("BACKUP_KEEP", "0")
    from app.config import get_settings

    get_settings.cache_clear()
    assert backup.snapshot() is None


def test_background_colour_and_gains():
    from app.colour import background_colour, gains

    def photo(background, body=(200, 150, 120)):
        image = Image.new("RGB", (600, 1000), background)
        image.paste(Image.new("RGB", (200, 800), body), (200, 100))  # the "body"
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=95)
        return buffer.getvalue()

    body_points = {
        "points": {
            "head": [0.5, 0.1, 0.9],
            "left_shoulder": [0.6, 0.25, 0.9],
            "right_shoulder": [0.4, 0.25, 0.9],
            "left_ankle": [0.55, 0.9, 0.9],
            "right_ankle": [0.45, 0.9, 0.9],
        }
    }
    warm = background_colour(photo((220, 200, 170)), body_points)
    neutral = background_colour(photo((200, 200, 200)), body_points)
    assert abs(warm[0] - 220) < 3 and abs(warm[2] - 170) < 3  # the body is not counted
    g = gains(warm, neutral)
    assert g[0] < 1 < g[2]  # less red, more blue to match the neutral reference
    assert gains(None, neutral) is None
    assert gains([1, 1, 1], [255, 255, 255]) == [2.0, 2.0, 2.0]  # clamped


def test_timeline_items_carry_colour_gain(alice, fake):  # noqa: F811
    fake(Similarity(), Similarity())
    for day in ("2024-01-01", "2024-02-01"):
        alice.post("/api/entries", data={"taken_on": day}, files={"front": textured_jpeg()})
    items = alice.get("/api/timeline", params={"slot": "front"}).json()["items"]
    assert items[0]["colour_gain"] == [1.0, 1.0, 1.0]  # the front reference is the target
    assert len(items[1]["colour_gain"]) == 3


def test_all_slots_are_evened_to_one_target(alice, fake):  # noqa: F811
    fake(Similarity(), Similarity())
    alice.post(
        "/api/entries",
        data={"taken_on": "2024-01-01"},
        files={"front": textured_jpeg(), "back": textured_jpeg()},
    )
    front = alice.get("/api/timeline", params={"slot": "front"}).json()["items"][0]
    back = alice.get("/api/timeline", params={"slot": "back"}).json()["items"][0]
    # The back reference is evened to the front reference, not left as is.
    assert front["colour_gain"] == [1.0, 1.0, 1.0]
    assert back["colour_gain"] is not None


class FakeSegmenter:
    """Marks the middle third of the photo as the person."""

    def mask(self, image, landmarks):
        mask = Image.new("L", image.size, 0)
        w, h = image.size
        mask.paste(255, (w // 3, 0, 2 * w // 3, h))
        return mask


def test_person_masks(alice, fake, monkeypatch, data_dir):  # noqa: F811
    from app import alignment_service

    monkeypatch.setattr(alignment_service, "get_segmenter", lambda: FakeSegmenter())
    fake(Similarity())
    entry = alice.post(
        "/api/entries", data={"taken_on": "2024-01-01"}, files={"front": textured_jpeg()}
    ).json()
    item = alice.get("/api/timeline", params={"slot": "front"}).json()["items"][0]
    assert item["urls"]["mask"]
    mask = Image.open(io.BytesIO(alice.get(item["urls"]["mask"]).content))
    assert mask.mode == "L" and mask.getpixel((mask.width // 2, 10)) > 200
    assert mask.getpixel((5, 10)) < 50

    files = list((data_dir / "photos").rglob("*_mask.jpg"))
    assert len(files) == 1
    alice.delete(f"/api/entries/{entry['id']}")
    assert not list((data_dir / "photos").rglob("*.jpg"))  # the mask goes with the photo


def test_no_mask_without_the_model(alice, fake):  # noqa: F811
    fake(Similarity())
    alice.post("/api/entries", data={"taken_on": "2024-01-01"}, files={"front": textured_jpeg()})
    item = alice.get("/api/timeline", params={"slot": "front"}).json()["items"][0]
    assert item["urls"]["mask"] is None


def test_exports_apply_the_viewer_look(alice, fake, monkeypatch):  # noqa: F811
    from app import alignment_service

    fake(Similarity(), Similarity())
    ids = []
    for day in ("2024-01-01", "2024-02-01"):
        entry = alice.post(
            "/api/entries", data={"taken_on": day}, files={"front": textured_jpeg()}
        ).json()
        ids.append(entry["photos"][0]["id"])
    params = {"a": ids[0], "b": ids[1]}
    plain = alice.get("/api/export/compare.png", params=params).content

    # Background blur without the segmentation model: refused, never silently unblurred.
    refused = alice.get("/api/export/compare.png", params={**params, "blur_background": True})
    assert refused.status_code == 422
    assert "background" in refused.json()["detail"]

    monkeypatch.setattr(alignment_service, "get_segmenter", lambda: FakeSegmenter())
    blurred = alice.get("/api/export/compare.png", params={**params, "blur_background": True})
    assert blurred.status_code == 200 and blurred.content != plain
    evened = alice.get("/api/export/compare.png", params={**params, "even_colours": True})
    assert evened.status_code == 200
    sheet = alice.get(
        "/api/export/sheet.png",
        params={"ids": ",".join(map(str, ids)), "blur_background": True, "even_colours": True},
    )
    assert sheet.status_code == 200


def test_apply_gains_and_background_blur():
    from app.render import apply_gains, blur_background

    image = Image.new("RGB", (60, 100), (100, 100, 100))
    assert apply_gains(image, [1.5, 1.0, 0.5]).getpixel((0, 0)) == (150, 100, 50)
    assert apply_gains(image, None) is image
    noisy = Image.effect_noise((60, 100), 80).convert("RGB")
    mask = Image.new("L", (60, 100), 0)
    mask.paste(255, (20, 0, 40, 100))
    out = blur_background(noisy, mask)
    assert out.getpixel((30, 50)) == noisy.getpixel((30, 50))  # the person stays sharp
    assert out.getpixel((5, 50)) != noisy.getpixel((5, 50))  # the room is blurred
