"""Colour evening: the background of a photo (wall, floor) should look the same in every
session, so the difference between a photo's background colour and the reference's tells
how its white balance and exposure differ. Per-channel gains that match the backgrounds
even the photos out without touching the body as a measured thing: the same gains apply to
the whole image, as a camera setting would.

The body is excluded with the landmarks' bounding box, generously expanded. Clipped pixels
(near black or white) are ignored. Pure numpy apart from loading the image.
"""

import io

import numpy as np
from PIL import Image

from app.alignment.anchors import MIN_SCORE

SAMPLE_HEIGHT = 300  # px: plenty for a median
COLOUR_RULES = 2  # bump when the measure changes: stored stats are recomputed at startup
GAIN_RANGE = (0.5, 2.0)


def background_colour(jpeg: bytes, landmarks: dict | None) -> list[float] | None:
    """Median RGB (0-255) of the background, or None when too little of it is visible."""
    image = Image.open(io.BytesIO(jpeg)).convert("RGB")
    scale = SAMPLE_HEIGHT / image.height
    image = image.resize((max(1, round(image.width * scale)), SAMPLE_HEIGHT), Image.Resampling.BOX)
    pixels = np.asarray(image, dtype=np.float32)
    h, w = pixels.shape[:2]
    mask = np.ones((h, w), dtype=bool)

    points = [
        (v[0], v[1])
        for v in (landmarks or {}).get("points", {}).values()
        if len(v) > 2 and v[2] >= MIN_SCORE
    ]
    if len(points) >= 4:
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        # The wall only: above hip height. The floor (often wood) takes a share of the frame
        # that changes with the framing, and would tint the correction.
        hips = [
            v[1] for n, v in landmarks["points"].items() if n.endswith("_hip") and v[2] >= MIN_SCORE
        ]
        mask[int((sum(hips) / len(hips) if hips else 0.55) * h) :, :] = False
        width = max(xs) - min(xs)
        left, right = min(xs) - 0.4 * width - 0.05, max(xs) + 0.4 * width + 0.05
        top = min(ys) - 0.1
        mask[max(0, int(top * h)) :, max(0, int(left * w)) : min(w, int(right * w) + 1)] = False
    else:  # no body found: the outer strips of the upper half only
        mask[:, int(0.15 * w) : int(0.85 * w)] = False
        mask[int(0.55 * h) :, :] = False

    sample = pixels[mask]
    sample = sample[(sample.min(axis=1) > 8) & (sample.max(axis=1) < 247)]
    if len(sample) < 0.02 * h * w:
        return None
    return [round(float(v), 2) for v in np.median(sample, axis=0)]


def gains(photo: list[float] | None, reference: list[float] | None) -> list[float] | None:
    """Per-channel multipliers that bring the photo's background to the reference's."""
    if not photo or not reference:
        return None
    out = [
        min(GAIN_RANGE[1], max(GAIN_RANGE[0], r / max(p, 1.0)))
        for p, r in zip(photo, reference, strict=True)
    ]
    return [round(g, 4) for g in out]
