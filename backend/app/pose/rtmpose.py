"""Top-down pose detection: YOLOX person detector, then RTMPose-x (Halpe26) on the crop.

Both are the official OpenMMLab ONNX exports, run with onnxruntime on the CPU. Preprocessing
follows the pipeline.json shipped with each model:
- YOLOX: keep-ratio resize to 640, pad with 114, BGR, raw 0..255 values.
- RTMPose: bbox center and scale with padding 1.25, crop resized to 288x384, RGB,
  normalized with the ImageNet mean and std. Output is SimCC (split ratio 2).

Precision measures, each one switchable so the alignment lab can measure it:
- the crop is cut with an antialiased resize from the full resolution image (a plain
  bilinear warp aliases when shrinking a 3000 px photo about 8 times, which adds jitter);
- sub-bin peak refinement of the SimCC vectors;
- a second pass on a box rebuilt from the first pass keypoints, so the result does not
  depend on the person detector's box;
- test-time augmentation: several crop paddings and shifts, plus a horizontal flip,
  merged with a robust weighted mean. The spread of the estimates is kept per keypoint.
"""

import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from app.pose.base import HALPE26, Keypoint, PoseResult, mirrored_name

POSE_MODEL = "rtmpose-x-halpe26-384x288.onnx"
DET_MODEL = "yolox-m-humanart.onnx"

POSE_W, POSE_H = 288, 384
SIMCC_SPLIT = 2.0
MEAN = np.array([123.675, 116.28, 103.53], dtype=np.float32)
STD = np.array([58.395, 57.12, 57.375], dtype=np.float32)
DET_SIZE = 640
DET_PAD_VALUE = 114
PERSON_LABEL = 0
MIN_PERSON_SCORE = 0.3

# Keypoints that span the body, used to rebuild the crop box after the first pass.
BOX_POINTS = (
    "head",
    "left_shoulder",
    "right_shoulder",
    "left_hip",
    "right_hip",
    "left_heel",
    "right_heel",
    "left_big_toe",
    "right_big_toe",
)


@dataclass(frozen=True)
class TTAConfig:
    paddings: tuple[float, ...] = (1.25,)
    # Shifts of the crop center, as fractions of the crop size.
    shifts: tuple[tuple[float, float], ...] = ((0.0, 0.0),)
    flip: bool = False
    antialias: bool = True
    subpixel: bool = True
    refine: bool = True

    @property
    def label(self) -> str:
        return (
            f"pad{len(self.paddings)}-shift{len(self.shifts)}"
            f"-flip{int(self.flip)}-aa{int(self.antialias)}"
            f"-sub{int(self.subpixel)}-ref{int(self.refine)}"
        )


TTA_NONE = TTAConfig(antialias=False, subpixel=False, refine=False)
TTA_DEFAULT = TTAConfig(
    paddings=(1.2, 1.3),
    shifts=((0.0, 0.0), (0.02, 0.02), (-0.02, -0.02)),
    flip=True,
)


def cpu_threads() -> int:
    """Threads for onnxruntime: FLEX_THREADS if set, else the container's CPU quota, else
    every core. onnxruntime sizes its pool from the host's cores; under a smaller cgroup
    quota the extra threads get throttled and inference ran twice as slow in production
    (9.9 s with 6 threads against 4.8 s with 4, for a 4-CPU quota)."""
    forced = os.environ.get("FLEX_THREADS")
    if forced and forced.isdigit() and int(forced) > 0:
        return int(forced)
    cores = os.cpu_count() or 1
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()[:2]
        if quota != "max":
            return max(1, min(cores, int(int(quota) / int(period))))
    except (OSError, ValueError):
        pass
    return cores


def _session(path: Path):
    import onnxruntime as ort

    # Belt and braces with ORT_DISABLE_TELEMETRY (set in app.pose before any import).
    ort.disable_telemetry_events()
    options = ort.SessionOptions()
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    options.intra_op_num_threads = cpu_threads()
    # No memory arena: each session's arena grew to its peak activations and never shrank,
    # so the three models held 2.2 GB after a few photos against 0.8 GB without (with
    # MALLOC_ARENA_MAX=2, set in the Dockerfile), for 3 % slower inference and identical output.
    options.enable_cpu_mem_arena = False
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def decode_simcc(vectors: np.ndarray, subpixel: bool) -> tuple[np.ndarray, np.ndarray]:
    """vectors: (..., bins). Returns (location in bins, peak value)."""
    idx = np.argmax(vectors, axis=-1)
    peak = np.take_along_axis(vectors, idx[..., None], axis=-1)[..., 0]
    loc = idx.astype(np.float64)
    if subpixel:
        bins = vectors.shape[-1]
        left = np.take_along_axis(vectors, np.clip(idx - 1, 0, bins - 1)[..., None], -1)[..., 0]
        right = np.take_along_axis(vectors, np.clip(idx + 1, 0, bins - 1)[..., None], -1)[..., 0]
        denom = left - 2 * peak + right
        with np.errstate(divide="ignore", invalid="ignore"):
            delta = np.where(denom < 0, 0.5 * (left - right) / denom, 0.0)
        inside = (idx > 0) & (idx < bins - 1)
        loc = loc + np.where(inside, np.clip(delta, -0.5, 0.5), 0.0)
    return loc, peak


def robust_mean(values: np.ndarray, weights: np.ndarray) -> tuple[np.ndarray, float]:
    """values: (n, 2). Weighted mean after dropping estimates far from the median."""
    median = np.median(values, axis=0)
    dist = np.linalg.norm(values - median, axis=1)
    mad = np.median(dist) * 1.4826 + 1e-6
    keep = dist <= 3 * mad + 0.5
    w = weights[keep] + 1e-9
    mean = (values[keep] * w[:, None]).sum(axis=0) / w.sum()
    spread = float(np.sqrt(np.mean(np.sum((values[keep] - mean) ** 2, axis=1) / 2)))
    return mean, spread


class RTMPoseDetector:
    name = "rtmpose-x-halpe26"

    def __init__(self, models_dir: Path, tta: TTAConfig = TTA_DEFAULT) -> None:
        self.tta = tta
        self.pose = _session(models_dir / POSE_MODEL)
        self.det = _session(models_dir / DET_MODEL)
        self.pose_input = self.pose.get_inputs()[0].name
        self.det_input = self.det.get_inputs()[0].name

    # --- person detection ---

    def find_person(self, image: np.ndarray) -> tuple[float, float, float, float] | None:
        h, w = image.shape[:2]
        ratio = min(DET_SIZE / h, DET_SIZE / w)
        resized = Image.fromarray(image).resize(
            (round(w * ratio), round(h * ratio)), Image.Resampling.BILINEAR
        )
        canvas = np.full((DET_SIZE, DET_SIZE, 3), DET_PAD_VALUE, dtype=np.float32)
        canvas[: resized.height, : resized.width] = np.asarray(resized, dtype=np.float32)
        tensor = canvas[:, :, ::-1].transpose(2, 0, 1)[None].copy()  # RGB -> BGR, NCHW
        dets, labels = self.det.run(None, {self.det_input: tensor})
        best = None
        for (x1, y1, x2, y2, score), label in zip(dets[0], labels[0], strict=True):
            if label != PERSON_LABEL or score < MIN_PERSON_SCORE:
                continue
            area = (x2 - x1) * (y2 - y1)
            if best is None or score * area > best[0]:
                best = (score * area, (x1 / ratio, y1 / ratio, x2 / ratio, y2 / ratio))
        return None if best is None else tuple(float(v) for v in best[1])

    # --- pose ---

    def _crops(
        self, padded: Image.Image, pad: int, box: tuple[float, float, float, float]
    ) -> tuple[np.ndarray, list[tuple[np.ndarray, float, bool]]]:
        """Build every TTA crop. Returns the batch and, per crop, (center, scale, flipped),
        where scale maps image pixels to crop pixels."""
        x1, y1, x2, y2 = box
        center0 = np.array([(x1 + x2) / 2, (y1 + y2) / 2])
        bw, bh = x2 - x1, y2 - y1
        # Fixed aspect ratio, as mmpose does.
        aspect = POSE_W / POSE_H
        if bw > bh * aspect:
            bh = bw / aspect
        else:
            bw = bh * aspect

        tensors, metas = [], []
        for padding in self.tta.paddings:
            size = np.array([bw, bh]) * padding
            scale = POSE_W / size[0]
            for sx, sy in self.tta.shifts:
                center = center0 + size * np.array([sx, sy])
                # Crop pixel u (center convention) <- image point center + (u - W/2) / scale.
                left = center[0] + (-0.5 - POSE_W / 2) / scale + 0.5 + pad
                top = center[1] + (-0.5 - POSE_H / 2) / scale + 0.5 + pad
                region = (left, top, left + POSE_W / scale, top + POSE_H / scale)
                if self.tta.antialias:
                    crop = padded.resize((POSE_W, POSE_H), Image.Resampling.BICUBIC, box=region)
                else:
                    data = (1 / scale, 0, region[0], 0, 1 / scale, region[1])
                    crop = padded.transform(
                        (POSE_W, POSE_H),
                        Image.Transform.AFFINE,
                        data,
                        resample=Image.Resampling.BILINEAR,
                    )
                array = (np.asarray(crop, dtype=np.float32) - MEAN) / STD
                for flipped in (False, True) if self.tta.flip else (False,):
                    a = array[:, ::-1] if flipped else array
                    tensors.append(a.transpose(2, 0, 1))
                    metas.append((center, scale, flipped))
        return np.stack(tensors).astype(np.float32), metas

    def _estimate(
        self, padded: Image.Image, pad: int, box: tuple[float, float, float, float]
    ) -> dict[str, Keypoint]:
        batch, metas = self._crops(padded, pad, box)
        simcc_x, simcc_y = self.pose.run(None, {self.pose_input: batch})
        loc_x, val_x = decode_simcc(simcc_x, self.tta.subpixel)
        loc_y, val_y = decode_simcc(simcc_y, self.tta.subpixel)
        scores = 0.5 * (val_x + val_y)

        estimates: dict[str, list[tuple[float, float, float]]] = {n: [] for n in HALPE26}
        for i, (center, scale, flipped) in enumerate(metas):
            for k, name in enumerate(HALPE26):
                u, v = loc_x[i, k] / SIMCC_SPLIT, loc_y[i, k] / SIMCC_SPLIT
                if flipped:
                    u = (POSE_W - 1) - u
                    name = mirrored_name(name)
                x = center[0] + (u - POSE_W / 2) / scale
                y = center[1] + (v - POSE_H / 2) / scale
                estimates[name].append((x, y, float(scores[i, k])))

        points = {}
        for name, values in estimates.items():
            arr = np.array(values)
            mean, spread = robust_mean(arr[:, :2], np.clip(arr[:, 2], 0, None))
            points[name] = Keypoint(float(mean[0]), float(mean[1]), float(arr[:, 2].mean()), spread)
        return points

    def detect(self, image: np.ndarray) -> PoseResult | None:
        box = self.find_person(image)
        if box is None:
            return None
        h, w = image.shape[:2]
        # Black border so crops near the edges stay inside the canvas (mmpose pads with 0).
        pad = int(0.75 * max(h, w))
        padded = Image.new("RGB", (w + 2 * pad, h + 2 * pad))
        padded.paste(Image.fromarray(image), (pad, pad))

        points = self._estimate(padded, pad, box)
        if self.tta.refine:
            refined = self._box_from_points(points)
            if refined is not None:
                box = refined
                points = self._estimate(padded, pad, box)
        return PoseResult(self.name, w, h, points, box)

    @staticmethod
    def _box_from_points(points: dict[str, Keypoint]) -> tuple[float, float, float, float] | None:
        good = [points[n] for n in BOX_POINTS if points[n].score > 0.3]
        if len(good) < 4:
            return None
        xs = np.array([p.x for p in good])
        ys = np.array([p.y for p in good])
        height = ys.max() - ys.min()
        # The keypoints stop at the head top and heels: give the box a margin like a detector
        # box (the 1.25 crop padding is applied on top, as in training).
        margin = 0.06 * height
        return (
            float(xs.min() - margin),
            float(ys.min() - margin),
            float(xs.max() + margin),
            float(ys.max() + margin),
        )
