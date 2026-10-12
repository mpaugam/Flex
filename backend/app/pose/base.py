"""Common types for pose detectors.

Coordinates convention (used everywhere in app.pose and app.alignment):
pixel centers sit at integer coordinates, so the top-left pixel covers [-0.5, 0.5) and an
image of width W spans [-0.5, W - 0.5). This is the OpenCV convention the models were
trained with. Normalized coordinates divide (x + 0.5) by the width, so they span [0, 1).
"""

from dataclasses import dataclass, field
from typing import Protocol

import numpy as np

# Halpe26 order (mmpose configs/_base_/datasets/halpe26.py).
HALPE26 = (
    "nose",
    "left_eye",
    "right_eye",
    "left_ear",
    "right_ear",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
    "head",
    "neck",
    "hip",
    "left_big_toe",
    "right_big_toe",
    "left_small_toe",
    "right_small_toe",
    "left_heel",
    "right_heel",
)


def mirrored_name(name: str) -> str:
    if name.startswith("left_"):
        return "right_" + name[5:]
    if name.startswith("right_"):
        return "left_" + name[6:]
    return name


@dataclass
class Keypoint:
    x: float  # pixels, center convention
    y: float
    score: float  # model confidence, 0..1 (roughly)
    spread: float = 0.0  # std of the test-time augmentation estimates, pixels


@dataclass
class PoseResult:
    model: str
    width: int
    height: int
    points: dict[str, Keypoint] = field(default_factory=dict)
    bbox: tuple[float, float, float, float] | None = None

    def to_json(self) -> dict:
        """Normalized form stored in Photo.landmarks: [x, y, score, spread], x and y in [0, 1),
        spread as a fraction of the image height."""
        return {
            "model": self.model,
            "points": {
                name: [
                    round((p.x + 0.5) / self.width, 6),
                    round((p.y + 0.5) / self.height, 6),
                    round(p.score, 4),
                    round(p.spread / self.height, 6),
                ]
                for name, p in self.points.items()
            },
            "edited": [],
        }


class PoseDetector(Protocol):
    name: str

    def detect(self, image: np.ndarray) -> PoseResult | None:
        """image: HxWx3 uint8 RGB. Returns None when no person is found."""
        ...
