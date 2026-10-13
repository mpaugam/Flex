"""Framing check: how a photo was shot compared with the reference of its timeline.

Alignment absorbs position, scale and tilt, so the timeline looks right anyway, but every
correction costs resolution and a different distance or height changes the proportions,
which no similarity can undo. Telling the user what was different makes the next session
better. Pure numpy, from data the alignment already has.
"""

import math
from dataclasses import dataclass

import numpy as np

from app.alignment.align import canonical_points
from app.alignment.anchors import MIN_SCORE

FARTHER = 1.10  # photo-to-reference scale above which the body was clearly smaller
CLOSER = 1 / FARTHER
TILT_DEG = 3.0
OFF_CENTRE = 0.08  # fraction of the photo width
STRETCH = 0.08  # same threshold as the camera hint
EDGE = 0.02  # fraction of the photo height kept free above the head and below the feet

FEET = ("left_heel", "right_heel", "left_ankle", "right_ankle", "left_big_toe", "right_big_toe")


@dataclass
class Hint:
    code: str  # farther, closer, tilted, left, right, proportions, head_edge, feet_edge
    value: float | None = None  # percent or degrees, rounded, when it helps


def _point(points, name):
    p = points.get(name)
    return np.array(p[:2]) if p is not None and p[2] >= MIN_SCORE else None


def _centre_x(points) -> float | None:
    hips = [p for p in (_point(points, "left_hip"), _point(points, "right_hip")) if p is not None]
    return float(np.mean([p[0] for p in hips])) if hips else None


def framing_hints(
    landmarks: dict | None,
    aspect: float,
    matrix: list[float] | None,
    reference_landmarks: dict | None,
    reference_aspect: float,
    stretch: float | None,
    mirrored: bool = False,
) -> list[Hint]:
    """matrix: the cached auto alignment (2x3, photo canonical -> reference canonical)."""
    if not landmarks:
        return []
    hints: list[Hint] = []
    if matrix is not None:
        m = np.array(matrix, dtype=float).reshape(2, 3)
        scale = math.hypot(m[0, 0], m[1, 0])
        tilt = math.degrees(math.atan2(m[1, 0], m[0, 0]))
        if scale > FARTHER:
            hints.append(Hint("farther", round((1 - 1 / scale) * 100)))
        elif scale < CLOSER:
            hints.append(Hint("closer", round((1 / scale - 1) * 100)))
        if abs(tilt) > TILT_DEG:
            hints.append(Hint("tilted", round(abs(tilt), 1)))
    if stretch is not None and abs(stretch) > STRETCH:
        hints.append(Hint("proportions", round(abs(stretch) * 100)))

    points = canonical_points(landmarks, aspect)
    if reference_landmarks and not mirrored:
        here = _centre_x(points)
        there = _centre_x(canonical_points(reference_landmarks, reference_aspect))
        if here is not None and there is not None:
            offset = here / aspect - there / reference_aspect  # fractions of each width
            if abs(offset) > OFF_CENTRE:
                hints.append(Hint("left" if offset < 0 else "right", round(abs(offset) * 100)))

    head = _point(points, "head")
    if head is not None and head[1] < EDGE:
        hints.append(Hint("head_edge"))
    feet = [p[1] for p in (_point(points, n) for n in FEET) if p is not None]
    if feet and max(feet) > 1 - EDGE:
        hints.append(Hint("feet_edge"))
    return hints
