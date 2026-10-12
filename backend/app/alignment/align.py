"""From stored landmarks (normalized) to a fitted photo -> reference transform."""

import numpy as np

from app.alignment.anchors import MIN_SCORE, PRIOR, anchor_names, facing
from app.alignment.fit import FitResult, robust_fit
from app.pose.base import mirrored_name

# Detector spread (fraction of image height) at which a keypoint's weight is halved.
SPREAD_HALF_WEIGHT = 0.003

Points = dict[str, tuple[float, float, float, float]]  # x_c, y_c, score, spread (canonical)


def canonical_points(landmarks: dict, aspect: float, mirror: bool = False) -> Points:
    """Normalized landmarks -> canonical units (height 1, width aspect). mirror flips the
    photo horizontally (side view facing the other way) and swaps left and right."""
    out: Points = {}
    for name, values in landmarks["points"].items():
        x, y, score = values[:3]
        spread = values[3] if len(values) > 3 else 0.0
        x_c = x * aspect
        if mirror:
            x_c, name = aspect - x_c, mirrored_name(name)
        out[name] = (x_c, y, score, spread)
    return out


def _mid(points: Points, a: str, b: str) -> np.ndarray | None:
    pa, pb = points.get(a), points.get(b)
    good = [p for p in (pa, pb) if p and p[2] >= MIN_SCORE]
    if not good:
        return None
    return np.mean([p[:2] for p in good], axis=0)


def body_height(points: Points) -> float | None:
    """Head top to mid-ankle distance, canonical units."""
    head = points.get("head")
    ankles = _mid(points, "left_ankle", "right_ankle")
    if head is None or head[2] < MIN_SCORE or ankles is None:
        return None
    return float(np.linalg.norm(np.array(head[:2]) - ankles))


def needs_mirror(photo_landmarks: dict, reference_landmarks: dict) -> bool:
    a, b = facing(photo_landmarks["points"]), facing(reference_landmarks["points"])
    return a is not None and b is not None and a != b


def align(
    photo_landmarks: dict,
    photo_aspect: float,
    reference_landmarks: dict,
    reference_aspect: float,
    slot: str,
    mirror: bool = False,
    prior: dict[str, float] | None = None,
) -> FitResult:
    prior = prior or PRIOR
    photo = canonical_points(photo_landmarks, photo_aspect, mirror)
    ref = canonical_points(reference_landmarks, reference_aspect)
    ref_raw = {n: list(v) for n, v in ref.items()}
    names = [
        n
        for n in anchor_names(slot, ref_raw)
        if n in photo and n in ref and photo[n][2] >= MIN_SCORE and ref[n][2] >= MIN_SCORE
    ]
    height = body_height(ref) or 0.0
    src = np.array([photo[n][:2] for n in names]).reshape(-1, 2)
    dst = np.array([ref[n][:2] for n in names]).reshape(-1, 2)
    weights = np.array(
        [
            prior.get(n, 0.5)
            * min(photo[n][2], ref[n][2], 1.0)
            / (1 + ((photo[n][3] + ref[n][3]) / SPREAD_HALF_WEIGHT) ** 2)
            for n in names
        ]
    )
    return robust_fit(src, dst, weights, height, names)
