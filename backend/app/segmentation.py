"""Person segmentation for the background blur (display and exports only).

U^2-Net "human seg" (Apache 2.0, run locally with onnxruntime like the pose model) gives a
soft mask of the person. It is stored next to the photo as a grey JPEG variant ("mask", the
size of the display variant) and only ever used to blur the background: alignment never
looks at it (alignment is on rigid skeleton anchors only, see CLAUDE.md).

The model sees a crop around the person found by the pose model, so a full-body photo is not
squeezed into a 320 px square with mostly background.
"""

import io
import logging
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from app.alignment.anchors import MIN_SCORE
from app.config import get_settings

log = logging.getLogger(__name__)

SEG_MODEL = "u2net-human-seg.onnx"
INPUT = 320
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
MARGIN = 0.12  # of the person's height, around the landmarks' box
MASK_HEIGHT = 1200  # same as the display variant

_lock = threading.Lock()


class PersonSegmenter:
    def __init__(self, models_dir: Path) -> None:
        from app.pose.rtmpose import _session  # same options, threads and no telemetry

        self.session = _session(models_dir / SEG_MODEL)
        self.input = self.session.get_inputs()[0].name

    def mask(self, image: Image.Image, landmarks: dict | None) -> Image.Image:
        """Soft mask (L, 0 = background, 255 = person) the size of image."""
        w, h = image.size
        box = _person_box(landmarks, w, h)
        crop = image.crop(box).convert("RGB")
        x = np.asarray(crop.resize((INPUT, INPUT), Image.Resampling.LANCZOS), dtype=np.float32)
        x = x / max(float(x.max()), 1.0)
        x = (x - MEAN) / STD
        x = x.transpose(2, 0, 1)[None].astype(np.float32)
        with _lock:
            out = self.session.run(None, {self.input: x})[0][0, 0]
        lo, hi = float(out.min()), float(out.max())
        out = (out - lo) / (hi - lo) if hi > lo else np.zeros_like(out)
        small = Image.fromarray((out * 255).astype(np.uint8), "L")
        full = Image.new("L", (w, h), 0)
        full.paste(
            small.resize((box[2] - box[0], box[3] - box[1]), Image.Resampling.BILINEAR), box[:2]
        )
        return full


def _person_box(landmarks: dict | None, w: int, h: int) -> tuple[int, int, int, int]:
    points = [
        (v[0] * w, v[1] * h)
        for v in (landmarks or {}).get("points", {}).values()
        if len(v) > 2 and v[2] >= MIN_SCORE
    ]
    if len(points) < 4:
        return (0, 0, w, h)
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    size = max(max(ys) - min(ys), max(xs) - min(xs))
    pad = MARGIN * size
    # Hands raised above the head, hair above the head landmark: more room on top and sides.
    left, right = min(xs) - 2 * pad, max(xs) + 2 * pad
    top, bottom = min(ys) - 1.5 * pad, max(ys) + pad
    return (max(0, int(left)), max(0, int(top)), min(w, int(right)), min(h, int(bottom)))


@lru_cache
def get_segmenter() -> PersonSegmenter | None:
    models_dir = get_settings().models_dir
    if not (models_dir / SEG_MODEL).exists():
        log.warning("Segmentation model not found in %s: background blur is disabled", models_dir)
        return None
    try:
        return PersonSegmenter(models_dir)
    except Exception:
        log.exception("Could not load the segmentation model: background blur is disabled")
        return None


def mask_jpeg(segmenter: PersonSegmenter, display_jpeg: bytes, landmarks: dict | None) -> bytes:
    """The mask variant of a photo, computed on its display variant."""
    image = Image.open(io.BytesIO(display_jpeg)).convert("RGB")
    mask = segmenter.mask(image, landmarks)
    if mask.height > MASK_HEIGHT:
        mask = mask.resize((round(mask.width * MASK_HEIGHT / mask.height), MASK_HEIGHT))
    out = io.BytesIO()
    mask.save(out, "JPEG", quality=90)
    return out.getvalue()
