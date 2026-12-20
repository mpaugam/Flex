import io
import time
from datetime import date, timedelta

import pytest
from PIL import Image

from app import alignment_service
from app.alignment.geometry import Similarity
from app.exports import day_text
from app.models import ReminderInterval
from app.render import BlurUnavailable, blur_face, face_box
from app.routers.reminders import add_month, reminder_status
from tests.conftest import register
from tests.images import make_image
from tests.test_detection_flow import FakeDetector


def jpeg():
    return ("p.jpg", make_image(), "image/jpeg")


def textured_jpeg():
    buffer = io.BytesIO()
    noisy_image().save(buffer, "JPEG", quality=95)
    return ("p.jpg", buffer.getvalue(), "image/jpeg")


@pytest.fixture
def fake(monkeypatch):
    def install(*transforms):
        detector = FakeDetector(transforms)
        monkeypatch.setattr(alignment_service, "get_detector", lambda: detector)

    return install


# --- reminders ---


def test_day_text_uses_one_short_month_form():
    # A range on a sheet footer once read "15 May 2026 – 20 December 2026".
    assert day_text(date(2026, 5, 15)) == "15 May 2026"
    assert day_text(date(2026, 12, 20)) == "20 Dec 2026"
    assert day_text(date(2026, 9, 1)) == "1 Sep 2026"


def test_add_month_clamps():
    assert add_month(date(2024, 1, 31)) == date(2024, 2, 29)
    assert add_month(date(2023, 1, 31)) == date(2023, 2, 28)
    assert add_month(date(2024, 12, 15)) == date(2025, 1, 15)


@pytest.mark.parametrize(
    ("interval", "last", "today", "due", "next_on"),
    [
        (ReminderInterval.weekly, date(2024, 1, 1), date(2024, 1, 7), False, date(2024, 1, 8)),
        (ReminderInterval.weekly, date(2024, 1, 1), date(2024, 1, 8), True, date(2024, 1, 8)),
        (ReminderInterval.biweekly, date(2024, 1, 1), date(2024, 1, 14), False, date(2024, 1, 15)),
        (ReminderInterval.monthly, date(2024, 1, 31), date(2024, 2, 29), True, date(2024, 2, 29)),
        (ReminderInterval.off, date(2020, 1, 1), date(2024, 1, 1), False, None),
    ],
)
def test_reminder_status(interval, last, today, due, next_on):
    status = reminder_status(last, interval, today)
    assert (status.due, status.next_due_on) == (due, next_on)


def test_reminder_api(client):
    register(client)
    first = client.get("/api/reminders/status").json()
    assert first["due"] is True and first["last_entry_on"] is None  # invite the first entry
    client.post("/api/entries", data={"taken_on": date.today().isoformat()}, files={})
    assert client.get("/api/reminders/status").json()["due"] is False
    old = (date.today() - timedelta(days=40)).isoformat()
    client.patch(
        f"/api/entries/{client.get('/api/entries').json()[0]['id']}", json={"taken_on": old}
    )
    status = client.get("/api/reminders/status").json()
    assert status["due"] is True
    assert status["last_entry_on"] == old


# --- face blur ---


def test_face_box_needs_landmarks():
    with pytest.raises(BlurUnavailable):
        face_box(None, 100, 200)


def test_face_box_none_when_face_not_visible():
    landmarks = {"points": {"nose": [0.5, -0.05, 0.1, 0], "left_ankle": [0.5, 0.9, 0.9, 0]}}
    assert face_box(landmarks, 600, 800) is None


def test_unsure_face_is_still_blurred():
    """Turned head, unsure face points: estimate from the shoulders, else from any face
    point in the frame, rather than leaving the face clear."""
    shoulders = {
        "points": {
            "nose": [0.5, 0.15, 0.1, 0],
            "left_shoulder": [0.6, 0.25, 0.9, 0],
            "right_shoulder": [0.4, 0.25, 0.9, 0],
        }
    }
    left, top, right, bottom = face_box(shoulders, 600, 800)
    assert left <= 0.45 * 600 and right >= 0.55 * 600
    assert top <= 0.08 * 800 and bottom >= 0.2 * 800

    only_nose = {"points": {"nose": [0.5, 0.15, 0.1, 0]}}
    left, top, right, bottom = face_box(only_nose, 600, 800)
    assert left < 300 < right and top < 120 < bottom


def detail(image: Image.Image) -> float:
    """Mean absolute difference between neighbouring pixels: fine detail."""
    import numpy as np

    a = np.asarray(image.convert("L"), dtype=float)
    return float(np.abs(np.diff(a, axis=1)).mean() + np.abs(np.diff(a, axis=0)).mean())


def noisy_image(seed=0) -> Image.Image:
    import numpy as np

    rng = np.random.default_rng(seed)
    return Image.fromarray(rng.integers(0, 255, (800, 600, 3), dtype=np.uint8))


FACE = {
    "points": {
        "head": [0.5, 0.06, 0.9, 0],
        "nose": [0.5, 0.15, 0.9, 0],
        "left_eye": [0.53, 0.13, 0.9, 0],
        "right_eye": [0.47, 0.13, 0.9, 0],
        "left_ear": [0.56, 0.14, 0.9, 0],
        "right_ear": [0.44, 0.14, 0.9, 0],
    }
}


def test_blur_destroys_face_detail_and_nothing_else():
    image = noisy_image()
    out = blur_face(image, FACE)
    face = (260, 60, 340, 140)  # inside the face, eyes and nose
    assert detail(out.crop(face)) < detail(image.crop(face)) / 20
    body = (0, 500, 600, 800)
    assert out.crop(body).tobytes() == image.crop(body).tobytes()


# --- compare image ---


def test_compare_png(client, fake):
    register(client)
    fake(Similarity(), Similarity(1.05, 0, 0, 0))
    a = client.post(
        "/api/entries",
        data={"taken_on": "2024-01-01", "weight": "80"},
        files={"front": textured_jpeg()},
    ).json()
    b = client.post(
        "/api/entries",
        data={"taken_on": "2024-03-01", "weight": "78"},
        files={"front": textured_jpeg()},
    ).json()
    pa, pb = a["photos"][0]["id"], b["photos"][0]["id"]
    response = client.get("/api/export/compare.png", params={"a": pa, "b": pb})
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    image = Image.open(io.BytesIO(response.content))
    assert image.height > 1200  # photos plus the caption band
    blurred = client.get("/api/export/compare.png", params={"a": pa, "b": pb, "blur_face": True})
    assert blurred.status_code == 200
    assert blurred.content != response.content


def test_social_cards_have_instagram_sizes(client, fake):
    register(client)
    fake(Similarity(), Similarity(1.05, 0, 0, 0), Similarity())
    ids = []
    for day, weight in (("2024-03-01", "78"), ("2024-01-01", "80")):  # newest first on purpose
        entry = client.post(
            "/api/entries",
            data={"taken_on": day, "weight": weight},
            files={"front": textured_jpeg()},
        ).json()
        ids.append(entry["photos"][0]["id"])
    for kind, size in (("story", (1080, 1920)), ("post", (1080, 1350))):
        response = client.get(
            "/api/export/social.png", params={"a": ids[0], "b": ids[1], "format": kind}
        )
        assert response.status_code == 200
        assert Image.open(io.BytesIO(response.content)).size == size
    bad = client.get("/api/export/social.png", params={"a": ids[0], "b": ids[1], "format": "x"})
    assert bad.status_code == 422
    side = client.post(
        "/api/entries", data={"taken_on": "2024-05-01"}, files={"side": textured_jpeg()}
    ).json()["photos"][0]["id"]
    mixed = client.get("/api/export/social.png", params={"a": ids[0], "b": side})
    assert mixed.status_code == 422


def test_sheet_panels_match_and_have_even_margins(client, fake):
    """Every photo the same size with the same caption band, weight or not, and a white
    margin on every side, top included."""
    from app.render import Panel, sheet

    photo = Image.new("RGB", (300, 500), (40, 40, 40))
    panels = [Panel(photo, "1 January 2024", "80.0 kg"), Panel(photo, "1 March 2024", "", "")]
    out = sheet(panels, 2, footer="Front · 2 sessions")
    margin = max(28, 500 // 26)
    assert out.width == 2 * margin + 2 * 300 + margin
    pixels = out.load()
    assert pixels[margin + 150, margin // 2] == (255, 255, 255)  # margin above the photo
    assert pixels[margin + 150, margin + 1] == (40, 40, 40)
    assert pixels[out.width - margin - 150, margin + 1] == (40, 40, 40)  # same top for both
    assert pixels[margin + 1, margin + 1] == (255, 255, 255)  # rounded corner

    # Timelapse frames: the same size with or without a weight.
    from app.render import caption

    assert caption(photo, ["1 January 2024", "80.0 kg"]).size == caption(photo, ["x", ""]).size


def test_contact_sheet_of_several_dates(client, fake):
    register(client)
    fake(Similarity(), Similarity(), Similarity())
    ids = []
    for day, weight in (("2024-01-01", "80"), ("2024-02-01", None), ("2024-03-01", "78")):
        data = {"taken_on": day, **({"weight": weight} if weight else {})}
        entry = client.post("/api/entries", data=data, files={"front": textured_jpeg()}).json()
        ids.append(entry["photos"][0]["id"])
    response = client.get("/api/export/sheet.png", params={"ids": ",".join(map(str, ids[::-1]))})
    assert response.status_code == 200
    assert "2024-01-01-to-2024-03-01" in response.headers["content-disposition"]
    image = Image.open(io.BytesIO(response.content))
    assert image.width > image.height  # one row of three
    one = client.get("/api/export/sheet.png", params={"ids": str(ids[0])})
    assert one.status_code == 422
    assert client.get("/api/export/sheet.png", params={"ids": "1,x"}).status_code == 422


def test_compare_png_refuses_blur_without_landmarks(client):
    register(client)
    a = client.post("/api/entries", data={"taken_on": "2024-01-01"}, files={"front": jpeg()}).json()
    b = client.post("/api/entries", data={"taken_on": "2024-02-01"}, files={"front": jpeg()}).json()
    params = {"a": a["photos"][0]["id"], "b": b["photos"][0]["id"]}
    assert client.get("/api/export/compare.png", params=params).status_code == 200
    refused = client.get("/api/export/compare.png", params={**params, "blur_face": True})
    assert refused.status_code == 422
    assert "blurred" in refused.json()["detail"]


def test_compare_png_needs_same_slot_and_ownership(client):
    register(client, "alice")
    e = client.post(
        "/api/entries", data={"taken_on": "2024-01-01"}, files={"front": jpeg(), "back": jpeg()}
    ).json()
    front, back = e["photos"][0]["id"], e["photos"][1]["id"]
    assert client.get("/api/export/compare.png", params={"a": front, "b": back}).status_code == 422
    client.cookies.clear()
    register(client, "mallory")
    assert client.get("/api/export/compare.png", params={"a": front, "b": front}).status_code == 404


# --- timelapse ---


def wait_for(client, job_id, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/export/timelapse/{job_id}").json()
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.2)
    raise AssertionError("timelapse did not finish")


@pytest.mark.parametrize("fmt", ["gif", "mp4"])
def test_timelapse(client, fake, fmt):
    register(client)
    fake(Similarity(), Similarity(1.02, 0, 0, 0), Similarity(0.98, 0, 0, 0))
    for day in ("2024-01-01", "2024-02-01", "2024-03-01"):
        client.post("/api/entries", data={"taken_on": day}, files={"front": jpeg()})
    started = client.post(
        "/api/export/timelapse", json={"slot": "front", "format": fmt, "seconds": 0.3}
    )
    assert started.status_code == 202
    job = wait_for(client, started.json()["id"])
    assert job["status"] == "done", job
    data = client.get(job["url"]).content
    if fmt == "gif":
        gif = Image.open(io.BytesIO(data))
        assert gif.n_frames == 3
        assert gif.info["duration"] == 300  # ms per photo
        # The wordmark sits at the bottom right of the caption band.
        frame = gif.convert("RGB")
        corner = frame.crop((frame.width * 3 // 4, frame.height - 40, frame.width, frame.height))
        assert len(corner.getcolors(maxcolors=1 << 24)) > 2
    else:
        assert data[4:8] == b"ftyp"
    # Same request again: served from the cache.
    again = client.post(
        "/api/export/timelapse", json={"slot": "front", "format": fmt, "seconds": 0.3}
    )
    assert again.json()["status"] == "done"


@pytest.mark.parametrize("card,size", [("story", (1080, 1920)), ("post", (1080, 1350))])
def test_animated_card(client, fake, card, size):
    register(client)
    fake(Similarity(), Similarity(1.02, 0, 0, 0), Similarity(0.98, 0, 0, 0))
    for day, weight in (("2024-01-01", "80"), ("2024-02-01", "79"), ("2024-03-01", "78")):
        client.post(
            "/api/entries", data={"taken_on": day, "weight": weight}, files={"front": jpeg()}
        )
    body = {"slot": "front", "format": "gif", "seconds": 0.3, "card": card}
    job = wait_for(client, client.post("/api/export/timelapse", json=body).json()["id"])
    assert job["status"] == "done", job
    gif = Image.open(io.BytesIO(client.get(job["url"]).content))
    assert gif.size == size
    # Three sessions; the first lingers twice as long and the last five times.
    durations = []
    for k in range(gif.n_frames):
        gif.seek(k)
        durations.append(gif.info["duration"])
    assert durations == [600, 300, 1500]
    assert client.post("/api/export/timelapse", json={**body, "card": "reel"}).status_code == 422


def test_timelapse_validation_and_privacy(client, fake):
    register(client, "alice")
    fake(Similarity())
    client.post("/api/entries", data={"taken_on": "2024-01-01"}, files={"front": jpeg()})
    one = client.post("/api/export/timelapse", json={"slot": "front"})
    assert one.status_code == 422
    client.post(
        "/api/entries", data={"taken_on": "2024-02-01"}, files={"front": jpeg()}
    )  # no landmarks
    blur = client.post("/api/export/timelapse", json={"slot": "front", "blur_face": True})
    assert blur.status_code == 422
    job = client.post("/api/export/timelapse", json={"slot": "front", "format": "gif"}).json()
    client.cookies.clear()
    register(client, "mallory")
    assert client.get(f"/api/export/timelapse/{job['id']}").status_code == 404
