"""Upload -> background detection -> per-slot alignment status, with a fake detector."""

import numpy as np
import pytest

from app import alignment_service
from app.alignment.geometry import Similarity
from app.pose.base import Keypoint, PoseResult
from tests.conftest import register
from tests.images import make_image
from tests.test_alignment import BODY


class FakeDetector:
    """Returns the synthetic BODY, transformed by a per-call similarity (canonical units)."""

    name = "fake"

    def __init__(self, transforms: list[Similarity | None]):
        self.transforms = list(transforms)

    def detect(self, image: np.ndarray) -> PoseResult | None:
        sim = self.transforms.pop(0)
        if sim is None:
            return None
        h, w = image.shape[:2]
        points = {}
        for name, (x, y) in BODY.items():
            # BODY is in canonical units of a square frame: center it in this image.
            cx, cy = sim.apply(np.array([[x, y]]))[0]
            px = (cx + (w / h - 1) / 2) * h - 0.5
            py = cy * h - 0.5
            points[name] = Keypoint(px, py, 0.95, 0.5)
        return PoseResult(self.name, w, h, points)


@pytest.fixture
def use_detector(monkeypatch):
    def install(*transforms):
        detector = FakeDetector(transforms)
        monkeypatch.setattr(alignment_service, "get_detector", lambda: detector)
        return detector

    return install


def jpeg():
    return ("p.jpg", make_image(), "image/jpeg")


def statuses(client) -> list[tuple[str, str]]:
    return [
        (e["taken_on"], p["align_status"])
        for e in client.get("/api/entries").json()
        for p in e["photos"]
    ]


def test_without_model_photos_are_poor(client):
    register(client)
    client.post("/api/entries", files={"front": jpeg()})
    assert statuses(client) == [("2024-02-11", "poor")]


def test_detection_then_alignment_status(client, use_detector):
    register(client)
    use_detector(Similarity(), Similarity(1.05, np.radians(1), 0.01, 0.0))
    client.post("/api/entries", data={"taken_on": "2024-01-01"}, files={"front": jpeg()})
    client.post("/api/entries", data={"taken_on": "2024-02-01"}, files={"front": jpeg()})
    assert statuses(client) == [("2024-01-01", "good"), ("2024-02-01", "good")]


def test_failed_detection_is_poor_and_others_still_align(client, use_detector):
    register(client)
    use_detector(Similarity(), None, Similarity(0.97, 0, 0, 0))
    for day in ("2024-01-01", "2024-02-01", "2024-03-01"):
        client.post("/api/entries", data={"taken_on": day}, files={"front": jpeg()})
    assert statuses(client) == [
        ("2024-01-01", "good"),
        ("2024-02-01", "poor"),
        ("2024-03-01", "good"),
    ]


def test_slots_are_independent(client, use_detector):
    register(client)
    use_detector(Similarity(), Similarity(), Similarity(1.02, 0, 0, 0))
    client.post(
        "/api/entries",
        data={"taken_on": "2024-01-01"},
        files={"front": jpeg(), "side": jpeg()},
    )
    client.post("/api/entries", data={"taken_on": "2024-02-01"}, files={"front": jpeg()})
    assert sorted(statuses(client)) == [
        ("2024-01-01", "good"),
        ("2024-01-01", "good"),
        ("2024-02-01", "good"),
    ]


def test_deleting_the_reference_promotes_the_next_photo(client, use_detector, data_dir):
    register(client)
    use_detector(Similarity(), Similarity(1.1, 0, 0.02, 0))
    first = client.post(
        "/api/entries", data={"taken_on": "2024-01-01"}, files={"front": jpeg()}
    ).json()
    client.post("/api/entries", data={"taken_on": "2024-02-01"}, files={"front": jpeg()})
    client.delete(f"/api/entries/{first['id']}")

    from app.db import get_sessionmaker
    from app.models import Photo

    with get_sessionmaker()() as db:
        (photo,) = db.query(Photo).all()
        assert photo.align_status == "good"
        assert photo.align_residual == 0.0  # it is the reference now
        assert photo.landmarks["model"] == "fake"
        assert len(photo.landmarks["points"]) == len(BODY)
