"""Timeline, reference, manual adjustment, landmark correction and review queue."""

import numpy as np
import pytest

from app.alignment.geometry import Similarity
from tests.conftest import register
from tests.images import make_image
from tests.test_alignment import BODY
from tests.test_detection_flow import FakeDetector

ASPECT = 600 / 800  # make_image() default size


@pytest.fixture
def fake(monkeypatch):
    from app import alignment_service

    def install(*transforms):
        detector = FakeDetector(transforms)
        monkeypatch.setattr(alignment_service, "get_detector", lambda: detector)
        return detector

    return install


@pytest.fixture
def alice(client):
    register(client)
    return client


def add(client, day, slot="front", label=None):
    data = {"taken_on": day}
    if label:
        data["bonus_label"] = label
    files = {slot: ("p.jpg", make_image(), "image/jpeg")}
    return client.post("/api/entries", data=data, files=files).json()["photos"][0]


def photo_point(sim: Similarity, name: str) -> np.ndarray:
    """Where FakeDetector puts a keypoint, in the photo's canonical frame."""
    x, y = sim.apply(np.array([BODY[name]]))[0]
    return np.array([x + (ASPECT - 1) / 2, y])


def apply_svg(matrix: list[float], point: np.ndarray) -> np.ndarray:
    a, b, c, d, e, f = matrix
    return np.array([a * point[0] + c * point[1] + e, b * point[0] + d * point[1] + f])


def timeline(client, slot="front", label=None):
    params = {"slot": slot} | ({"label": label} if label else {})
    response = client.get("/api/timeline", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_timeline_matrices_bring_joints_onto_the_reference(alice, fake):
    sims = [Similarity(), Similarity(1.15, np.radians(2), 0.03, -0.02)]
    fake(*sims)
    add(alice, "2024-01-01")
    add(alice, "2024-02-01")
    data = timeline(alice)
    assert data["ref_aspect"] == pytest.approx(ASPECT)
    first, second = data["items"]
    assert first["is_reference"] and not second["is_reference"]
    assert first["matrix"] == pytest.approx([1, 0, 0, 1, 0, 0])
    for name in ("head", "left_hip", "right_ankle"):
        moved = apply_svg(second["matrix"], photo_point(sims[1], name))
        assert moved == pytest.approx(photo_point(sims[0], name), abs=1e-4)
    assert second["align_status"] == "good"
    assert [i["taken_on"] for i in data["items"]] == ["2024-01-01", "2024-02-01"]


def test_photo_without_landmarks_is_centered_and_poor(alice):
    add(alice, "2024-01-01")  # no model: no landmarks
    item = timeline(alice)["items"][0]
    assert item["align_status"] == "poor"
    assert item["matrix"] == pytest.approx([1, 0, 0, 1, 0, 0])


def test_choosing_a_reference(alice, fake):
    sims = [Similarity(), Similarity(1.2, 0, 0.05, 0)]
    fake(*sims)
    add(alice, "2024-01-01")
    second = add(alice, "2024-02-01")
    assert alice.post(f"/api/photos/{second['id']}/reference").status_code == 204
    data = timeline(alice)
    assert data["reference_id"] == second["id"]
    assert data["reference_is_chosen"] is True
    items = {i["photo_id"]: i for i in data["items"]}
    assert items[second["id"]]["matrix"] == pytest.approx([1, 0, 0, 1, 0, 0])
    first = data["items"][0]
    moved = apply_svg(first["matrix"], photo_point(sims[0], "neck"))
    assert moved == pytest.approx(photo_point(sims[1], "neck"), abs=1e-4)

    alice.delete(f"/api/photos/{second['id']}/reference")
    assert timeline(alice)["reference_id"] == first["photo_id"]


def test_manual_adjustment_belongs_to_its_reference(alice, fake):
    fake(Similarity(), Similarity(), Similarity())
    a = add(alice, "2024-01-01")
    b = add(alice, "2024-02-01")
    c = add(alice, "2024-03-01")
    assert alice.patch(f"/api/photos/{a['id']}/adjust", json={"dx": 0.1}).status_code == 400

    assert (
        alice.patch(f"/api/photos/{b['id']}/adjust", json={"dx": 0.05, "rot": 2}).status_code == 204
    )
    item = timeline(alice)["items"][1]
    assert item["align_status"] == "manual"
    assert item["adjust"] == {"dx": 0.05, "dy": 0.0, "scale": 1.0, "rot": 2.0}
    # Rotation about the stage center, then the shift: the center moves by exactly dx.
    center = np.array([ASPECT / 2, 0.5])
    assert apply_svg(item["matrix"], center) == pytest.approx(center + [0.05, 0], abs=1e-9)

    # Another reference: the adjustment no longer applies, but is kept.
    alice.post(f"/api/photos/{c['id']}/reference")
    item = timeline(alice)["items"][1]
    assert item["align_status"] == "good"
    assert item["adjust"] is None
    # Back to the first reference: restored.
    alice.post(f"/api/photos/{a['id']}/reference")
    assert timeline(alice)["items"][1]["align_status"] == "manual"

    assert alice.delete(f"/api/photos/{b['id']}/adjust").status_code == 204
    item = timeline(alice)["items"][1]
    assert item["align_status"] == "good"
    assert item["adjust"] is None


def test_adjustment_validation(alice, fake):
    fake(Similarity(), Similarity())
    add(alice, "2024-01-01")
    b = add(alice, "2024-02-01")
    assert alice.patch(f"/api/photos/{b['id']}/adjust", json={"scale": 5}).status_code == 422
    assert alice.patch(f"/api/photos/{b['id']}/adjust", json={"rot": 90}).status_code == 422


def test_correcting_landmarks_refits(alice, fake, data_dir):
    fake(Similarity(), Similarity())
    add(alice, "2024-01-01")
    b = add(alice, "2024-02-01")
    before = timeline(alice)["items"][1]["matrix"]

    # Move the head and both shoulders by hand: the fit must follow.
    moved = {}
    for name in ("head", "left_shoulder", "right_shoulder", "neck"):
        x, y = photo_point(Similarity(), name)
        moved[name] = [x / ASPECT, y + 0.03]
    response = alice.put(f"/api/photos/{b['id']}/landmarks", json={"points": moved})
    assert response.status_code == 204
    after = timeline(alice)["items"][1]["matrix"]
    assert after != pytest.approx(before)

    from app.db import get_sessionmaker
    from app.models import Photo

    with get_sessionmaker()() as db:
        photo = db.get(Photo, b["id"])
        assert sorted(photo.landmarks["edited"]) == sorted(moved)
        assert photo.landmarks["points"]["head"][2] == 1.0


def test_landmark_correction_validation(alice, fake):
    fake(Similarity())
    photo = add(alice, "2024-01-01")
    url = f"/api/photos/{photo['id']}/landmarks"
    assert alice.put(url, json={"points": {"elbow_tip": [0.5, 0.5]}}).status_code == 422
    assert alice.put(url, json={"points": {"head": [1.5, 0.5]}}).status_code == 422
    assert alice.put(url, json={"points": {}}).status_code == 422


def test_correction_needs_detected_landmarks(alice):
    photo = add(alice, "2024-01-01")
    url = f"/api/photos/{photo['id']}/landmarks"
    assert alice.put(url, json={"points": {"head": [0.5, 0.1]}}).status_code == 409


def test_realign_runs_detection_again(alice, fake):
    fake(None, Similarity())  # first detection fails, the second works
    photo = add(alice, "2024-01-01")
    assert timeline(alice)["items"][0]["align_status"] == "poor"
    assert alice.post(f"/api/photos/{photo['id']}/realign").status_code == 202
    assert timeline(alice)["items"][0]["align_status"] == "good"


def test_review_queue(alice, fake):
    fake(Similarity(), None, Similarity(1.0, np.radians(35), 0, 0))
    add(alice, "2024-01-01")
    add(alice, "2024-02-01")
    add(alice, "2024-03-01")
    queue = alice.get("/api/alignment/review").json()
    assert [(q["taken_on"], q["align_status"], q["align_reason"]) for q in queue] == [
        ("2024-03-01", "poor", "rotation too large"),
        ("2024-02-01", "poor", "no landmarks"),
    ]
    assert queue[0]["thumb"].endswith("size=thumb")


def test_timeline_slots_group_bonus_labels(alice):
    add(alice, "2024-01-01")
    add(alice, "2024-01-01", "bonus", "Biceps")
    add(alice, "2024-02-01", "bonus", "biceps ")
    add(alice, "2024-02-01", "bonus", "Back double")
    slots = alice.get("/api/timeline/slots").json()
    assert [(s["slot"], (s["label"] or "").lower(), s["count"]) for s in slots] == [
        ("front", "", 1),
        ("bonus", "back double", 1),
        ("bonus", "biceps", 2),
    ]
    assert len(timeline(alice, "bonus", "BICEPS")["items"]) == 2


def test_stale_cache_is_rebuilt(alice, fake):
    fake(Similarity(), Similarity(1.1, 0, 0, 0))
    add(alice, "2024-01-01")
    add(alice, "2024-02-01")
    from app.db import get_sessionmaker
    from app.models import Photo

    with get_sessionmaker()() as db:
        for photo in db.query(Photo):
            photo.align_matrix = None
        db.commit()
    items = timeline(alice)["items"]
    assert items[1]["matrix"][0] == pytest.approx(1 / 1.1, abs=1e-4)


def test_suggested_reference_needs_three_photos(alice, fake):
    fake(Similarity(), Similarity(1.05, 0, 0, 0), Similarity(0.95, 0, 0, 0))
    add(alice, "2024-01-01")
    add(alice, "2024-02-01")
    assert timeline(alice)["suggested_reference_id"] is None
    add(alice, "2024-03-01")
    ids = [i["photo_id"] for i in timeline(alice)["items"]]
    assert timeline(alice)["suggested_reference_id"] in ids


def test_timeline_is_private(client, fake):
    fake(Similarity())
    register(client, "alice")
    photo = add(client, "2024-01-01")
    client.cookies.clear()
    register(client, "mallory")
    assert timeline(client)["items"] == []
    for method, url in (
        ("post", f"/api/photos/{photo['id']}/reference"),
        ("patch", f"/api/photos/{photo['id']}/adjust"),
        ("put", f"/api/photos/{photo['id']}/landmarks"),
        ("post", f"/api/photos/{photo['id']}/realign"),
    ):
        body = {"points": {"head": [0.5, 0.5]}} if method == "put" else {}
        assert getattr(client, method)(url, json=body).status_code == 404
    assert client.get("/api/alignment/review").json() == []


def test_guides_come_from_the_reference(alice, fake):
    fake(Similarity())
    add(alice, "2024-01-01")
    guides = timeline(alice)["guides"]
    assert list(guides) == ["head", "shoulders", "hips", "knees", "feet"]
    assert guides["head"] == pytest.approx(BODY["head"][1], abs=1e-3)
    assert guides["feet"] == pytest.approx(BODY["left_heel"][1], abs=1e-3)
    assert guides["head"] < guides["shoulders"] < guides["hips"] < guides["knees"] < guides["feet"]


def test_photo_alignment_detail(alice, fake):
    fake(Similarity(), Similarity(), Similarity(1.1, 0, 0, 0))
    a = add(alice, "2024-01-01")
    b = add(alice, "2024-02-01")
    c = add(alice, "2024-03-01")
    alice.patch(f"/api/photos/{b['id']}/adjust", json={"dx": 0.02})

    detail = alice.get(f"/api/photos/{c['id']}/alignment").json()
    assert detail["reference"]["photo_id"] == a["id"]
    assert detail["previous_adjust"] == {"dx": 0.02, "dy": 0.0, "scale": 1.0, "rot": 0.0}
    assert detail["adjust"] is None
    assert detail["is_reference"] is False
    assert len(detail["landmarks"]) == len(BODY)
    assert all(len(v) == 3 for v in detail["landmarks"].values())
    assert detail["auto_matrix"][0] == pytest.approx(1 / 1.1, abs=1e-4)
    assert set(detail["guides"]) == {"head", "shoulders", "hips", "knees", "feet"}

    ref = alice.get(f"/api/photos/{a['id']}/alignment").json()
    assert ref["is_reference"] is True
    assert ref["previous_adjust"] is None


def test_photo_alignment_without_landmarks(alice):
    photo = add(alice, "2024-01-01")
    detail = alice.get(f"/api/photos/{photo['id']}/alignment").json()
    assert detail["landmarks"] is None
    assert detail["auto_matrix"] == pytest.approx([1, 0, 0, 1, 0, 0])


def test_frame_has_a_fixed_aspect_and_holds_the_whole_body(alice, fake):
    fake(Similarity())
    add(alice, "2024-01-01")
    x, y, w, h = timeline(alice)["frame"]
    assert w / h == pytest.approx(0.6)
    assert y < BODY["head"][1] and y + h > BODY["right_big_toe"][1]
    center = BODY["hip"][0] + (ASPECT - 1) / 2
    assert x < center < x + w


def test_statuses_are_refitted_when_the_rules_change(alice, fake):
    from app import alignment_service
    from app.app_settings import set_value
    from app.db import get_sessionmaker
    from app.models import Photo

    fake(Similarity(), Similarity())
    add(alice, "2024-01-01")
    second = add(alice, "2024-02-01")
    with get_sessionmaker()() as db:
        photo = db.get(Photo, second["id"])
        photo.align_status = "poor"  # cached under older rules
        set_value(db, alignment_service.RULES_KEY, alignment_service.ALIGNMENT_RULES - 1)
        db.commit()
    alignment_service.refresh_if_rules_changed()
    assert timeline(alice)["items"][1]["align_status"] == "good"
    with get_sessionmaker()() as db:
        assert db.get(Photo, second["id"]).align_status == "good"
