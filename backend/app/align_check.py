"""Alignment lab: run detection and alignment on a folder of photos and write diagnostics.

    python -m app.align_check <folder> [--slot front] [--out lab_output/front]
                              [--reference FILE_STEM] [--tta default|none] [--no-cache]

The folder holds the photos of one slot, named so that sorting by name sorts by date
(for example 2024-02-11.jpg). Outputs, in --out:
- overlays/<name>.jpg   aligned photo with the reference ghost, anchors and guide lines
- residuals.csv         fit quality per photo, residual per anchor
- jumps.csv             joint movement between consecutive photos after alignment
- contact_sheet.jpg     aligned thumbnails with the guide lines
- flipbook_aligned.gif  what scrubbing the timeline will look like
- flipbook_raw.gif      the same without alignment, for comparison
Detection results are cached in <out>/cache so re-running a fitting change is fast.

Real photos must stay out of git: keep them in testdata/private/ and outputs in lab_output/.
"""

import argparse
import csv
import hashlib
import io
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.alignment.align import align, body_height, canonical_points, needs_mirror
from app.alignment.anchors import JUMP_POINTS, MIN_SCORE, PRIORS
from app.alignment.fit import FitResult
from app.alignment.geometry import (
    apply,
    canonical_to_pixel,
    compose,
    invert,
    pillow_affine_data,
    pixel_to_canonical,
    scaling,
    translation,
)
from app.config import get_settings
from app.imaging import process_upload
from app.pose.rtmpose import TTA_DEFAULT, TTA_NONE, RTMPoseDetector

TTA_PRESETS = {"default": TTA_DEFAULT, "none": TTA_NONE}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}
GUIDES = (
    ("head", ("head",)),
    ("shoulders", ("left_shoulder", "right_shoulder")),
    ("hips", ("left_hip", "right_hip")),
    ("knees", ("left_knee", "right_knee")),
    ("ankles", ("left_ankle", "right_ankle")),
)
EVAL_POINTS = JUMP_POINTS
COLORS = {
    "ref": (40, 200, 90),
    "photo": (230, 40, 40),
    "outlier": (150, 150, 150),
    "guide": (0, 170, 230),
}
STATUS_COLORS = {"good": (40, 160, 70), "review": (220, 140, 0), "poor": (210, 40, 40)}


@dataclass
class Sample:
    path: Path
    landmarks: dict | None
    display: Image.Image  # display variant, upright, metadata-free
    aspect: float
    seconds: float

    @property
    def name(self) -> str:
        return self.path.stem


def font(size: int) -> ImageFont.ImageFont:
    return ImageFont.load_default(size=size)


def load_sample(path: Path, detector: RTMPoseDetector, cache_dir: Path | None) -> Sample:
    data = path.read_bytes()
    processed = process_upload(data)
    display = Image.open(io.BytesIO(processed.variants["display"])).convert("RGB")
    aspect = processed.width / processed.height
    key = hashlib.sha256(data).hexdigest()[:16]
    cache = cache_dir / f"{key}_{detector.name}_{detector.tta.label}.json" if cache_dir else None
    if cache and cache.exists():
        return Sample(path, json.loads(cache.read_text()), display, aspect, 0.0)

    full = np.asarray(Image.open(io.BytesIO(processed.variants["full"])).convert("RGB"))
    start = time.perf_counter()
    result = detector.detect(full)
    seconds = time.perf_counter() - start
    landmarks = result.to_json() if result else None
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(landmarks))
    return Sample(path, landmarks, display, aspect, seconds)


def guide_levels(points) -> dict[str, float]:
    levels = {}
    for label, names in GUIDES:
        ys = [points[n][1] for n in names if n in points and points[n][2] >= MIN_SCORE]
        if ys:
            levels[label] = float(np.mean(ys))
    return levels


def render_aligned(
    sample: Sample, transform: np.ndarray, ref_aspect: float, height: int
) -> Image.Image:
    """Resample the photo once into the reference frame. transform: photo canonical ->
    reference canonical."""
    width = round(ref_aspect * height)
    out_to_in = compose(
        canonical_to_pixel(sample.display.height),
        compose(invert(transform), pixel_to_canonical(height)),
    )
    return sample.display.transform(
        (width, height),
        Image.Transform.AFFINE,
        pillow_affine_data(out_to_in),
        resample=Image.Resampling.BICUBIC,
        fillcolor=(245, 246, 248),
    )


def render_raw(sample: Sample, ref_aspect: float, height: int) -> Image.Image:
    """Photo scaled to the canvas height and centered, no alignment."""
    shift = (ref_aspect - sample.aspect) / 2
    return render_aligned(sample, translation(shift, 0.0), ref_aspect, height)


def draw_guides(draw: ImageDraw.ImageDraw, levels: dict[str, float], width: int, height: int):
    for y in levels.values():
        draw.line([(0, y * height), (width, y * height)], fill=COLORS["guide"], width=1)


def draw_overlay(
    sample: Sample,
    reference: Sample,
    fit: FitResult,
    transform: np.ndarray,
    mirror: bool,
    height: int,
) -> Image.Image:
    ref_aspect = reference.aspect
    photo_img = render_aligned(sample, transform, ref_aspect, height)
    ref_img = render_aligned(reference, np.eye(2, 3), ref_aspect, height)
    image = Image.blend(photo_img, ref_img, 0.4)
    draw = ImageDraw.Draw(image)
    ref_points = canonical_points(reference.landmarks, ref_aspect)
    photo_points = canonical_points(sample.landmarks, sample.aspect, mirror)
    draw_guides(draw, guide_levels(ref_points), image.width, height)

    r = max(3, height // 200)
    for i, name in enumerate(fit.names):
        rx, ry = np.array(ref_points[name][:2]) * height
        px, py = apply(transform, np.array([photo_points[name][:2]]))[0] * height
        draw.ellipse([rx - r, ry - r, rx + r, ry + r], outline=COLORS["ref"], width=2)
        color = COLORS["photo"] if fit.inliers[i] else COLORS["outlier"]
        draw.line([(px - r, py - r), (px + r, py + r)], fill=color, width=2)
        draw.line([(px - r, py + r), (px + r, py - r)], fill=color, width=2)
        draw.line([(rx, ry), (px, py)], fill=color, width=1)

    rms = "n/a" if np.isnan(fit.rms) else f"{fit.rms * 100:.2f}%"
    label = f"{sample.name}  {fit.status}  rms {rms}  inliers {fit.n_inliers}/{len(fit.names)}"
    if fit.reason:
        label += f"  ({fit.reason})"
    draw.rectangle([0, 0, image.width, 28], fill=(255, 255, 255))
    draw.text((8, 6), label, fill=STATUS_COLORS[fit.status], font=font(16))
    return image


def contact_sheet(frames: list[tuple[str, Image.Image]], columns: int = 6) -> Image.Image:
    tw, th = frames[0][1].size
    rows = (len(frames) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * tw, rows * (th + 22)), "white")
    draw = ImageDraw.Draw(sheet)
    for i, (label, frame) in enumerate(frames):
        x, y = (i % columns) * tw, (i // columns) * (th + 22)
        sheet.paste(frame, (x, y))
        draw.text((x + 4, y + th + 3), label, fill="black", font=font(14))
    return sheet


def proportions(points) -> dict[str, float]:
    """Skeleton ratios that a change of camera distance or height shifts."""

    def mid(a, b):
        pa, pb = points.get(a), points.get(b)
        if not pa or not pb or min(pa[2], pb[2]) < MIN_SCORE:
            return None
        return (np.array(pa[:2]) + np.array(pb[:2])) / 2

    out = {}
    sh, hp = mid("left_shoulder", "right_shoulder"), mid("left_hip", "right_hip")
    an, head = mid("left_ankle", "right_ankle"), points.get("head")
    if sh is not None and hp is not None:
        torso = np.linalg.norm(sh - hp)
        ls, rs = points["left_shoulder"], points["right_shoulder"]
        out["shoulder_width_over_torso"] = abs(ls[0] - rs[0]) / torso
        if an is not None and head is not None:
            out["legs_over_upper_body"] = np.linalg.norm(hp - an) / np.linalg.norm(
                np.array(head[:2]) - hp
            )
    return out


def run(
    folder: Path,
    slot: str,
    out: Path,
    reference_name: str | None,
    tta: str,
    cache: bool,
    prior: str,
):
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
    if not files:
        sys.exit(f"No photos in {folder}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "overlays").mkdir(exist_ok=True)

    detector = RTMPoseDetector(get_settings().models_dir, TTA_PRESETS[tta])
    print(f"{len(files)} photos, detector {detector.name} ({detector.tta.label})")
    samples = []
    for path in files:
        sample = load_sample(path, detector, out / "cache" if cache else None)
        state = "cached" if sample.seconds == 0 else f"{sample.seconds:.1f}s"
        print(f"  detect {path.name}: {'ok' if sample.landmarks else 'NO PERSON'} ({state})")
        samples.append(sample)

    usable = [s for s in samples if s.landmarks]
    if reference_name == "medoid":
        reference = medoid(usable, slot, PRIORS[prior])
    else:
        reference = next((s for s in usable if s.name == reference_name), usable[0])
    ref_points = canonical_points(reference.landmarks, reference.aspect)
    ref_height = body_height(ref_points)
    print(f"reference: {reference.name}, body height {ref_height:.3f} (canonical units)")

    rows, transforms, frames_aligned, frames_raw, sheet = [], {}, [], [], []
    anchor_columns: list[str] = []
    gif_h, sheet_h, overlay_h = 640, 360, 1200
    ref_levels = guide_levels(ref_points)
    for sample in usable:
        mirror = slot == "side" and needs_mirror(sample.landmarks, reference.landmarks)
        fit = align(
            sample.landmarks,
            sample.aspect,
            reference.landmarks,
            reference.aspect,
            slot,
            mirror,
            PRIORS[prior],
        )
        transform = fit.transform.matrix
        if mirror:
            # Mirror the photo in its own canonical frame before the fitted transform.
            transform = compose(transform, compose(translation(sample.aspect, 0), scaling(-1, 1)))
        transforms[sample.name] = (transform, mirror, fit)

        draw_overlay(sample, reference, fit, transform, mirror, overlay_h).save(
            out / "overlays" / f"{sample.name}.jpg", quality=88
        )
        for h, target in ((gif_h, frames_aligned), (sheet_h, sheet)):
            frame = render_aligned(sample, transform, reference.aspect, h)
            draw = ImageDraw.Draw(frame)
            draw_guides(draw, ref_levels, frame.width, h)
            if target is frames_aligned:
                draw.text((8, 8), sample.name, fill=(20, 20, 20), font=font(18))
                target.append(frame)
            else:
                target.append((f"{sample.name} {fit.status} {fit.rms * 100:.2f}%", frame))
        raw = render_raw(sample, reference.aspect, gif_h)
        ImageDraw.Draw(raw).text((8, 8), sample.name, fill=(20, 20, 20), font=font(18))
        frames_raw.append(raw)

        photo_points = canonical_points(sample.landmarks, sample.aspect)
        spreads = [v[3] for v in photo_points.values() if v[2] >= MIN_SCORE]
        row = {
            "photo": sample.name,
            "status": fit.status,
            "reason": fit.reason,
            "anchors": len(fit.names),
            "inliers": fit.n_inliers,
            "rms_pct": round(fit.rms * 100, 3),
            "model_rms_pct": round(fit.model_rms * 100, 3),
            "stretch_pct": round(fit.stretch * 100, 2),
            "max_pct": round(float(np.nanmax(fit.residuals[fit.inliers])) * 100, 3)
            if fit.n_inliers
            else "",
            "scale": round(fit.transform.scale, 4),
            "rotation_deg": round(float(np.degrees(fit.transform.rotation)), 3),
            "mirrored": mirror,
            "mean_score": round(float(np.mean([v[2] for v in photo_points.values()])), 3),
            "mean_spread_pct": round(float(np.mean(spreads)) * 100, 3) if spreads else "",
            "detect_seconds": round(sample.seconds, 2),
        }
        row.update({k: round(v, 4) for k, v in proportions(photo_points).items()})
        for name, res, inl in zip(fit.names, fit.residuals, fit.inliers, strict=True):
            key = f"res_{name}"
            if key not in anchor_columns:
                anchor_columns.append(key)
            row[key] = f"{res * 100:.2f}" + ("" if inl else "*")
        rows.append(row)

    jumps = consecutive_jumps(usable, transforms, slot, ref_height)
    write_csv(out / "residuals.csv", rows, anchor_columns)
    write_csv(out / "jumps.csv", jumps, [])
    contact_sheet(sheet).save(out / "contact_sheet.jpg", quality=88)
    for name, frames in (
        ("flipbook_aligned.gif", frames_aligned),
        ("flipbook_raw.gif", frames_raw),
    ):
        frames[0].save(out / name, save_all=True, append_images=frames[1:], duration=450, loop=0)
    summarize(rows, jumps, out)


def consecutive_jumps(samples, transforms, slot, ref_height) -> list[dict]:
    """How far the anchors move between consecutive photos once both are aligned, as a
    fraction of the reference body height. This is what the eye sees when scrubbing."""
    out = []
    for a, b in zip(samples, samples[1:], strict=False):
        ta, ma, fa = transforms[a.name]
        tb, mb, fb = transforms[b.name]
        pa = canonical_points(a.landmarks, a.aspect, ma)
        pb = canonical_points(b.landmarks, b.aspect, mb)
        if slot == "side":
            names = [n for n in fa.names if n in fb.names]
        elif slot == "bonus":
            names = [n for n in EVAL_POINTS if n in fa.names]
        else:
            names = list(EVAL_POINTS)
        common = [n for n in names if pa[n][2] >= MIN_SCORE and pb[n][2] >= MIN_SCORE]
        if not common:
            continue
        xa = apply(ta, np.array([pa[n][:2] for n in common]))
        xb = apply(tb, np.array([pb[n][:2] for n in common]))
        d = np.linalg.norm(xa - xb, axis=1) / ref_height
        worst = common[int(np.argmax(d))]
        out.append(
            {
                "from": a.name,
                "to": b.name,
                "rms_jump_pct": round(float(np.sqrt(np.mean(d**2))) * 100, 3),
                "median_jump_pct": round(float(np.median(d)) * 100, 3),
                "worst_anchor": worst,
                "worst_jump_pct": round(float(d.max()) * 100, 3),
            }
        )
    return out


def medoid(samples: list[Sample], slot: str, prior: dict) -> Sample:
    """The photo whose alignment to all the others has the smallest total residual."""
    best, best_cost = samples[0], float("inf")
    for ref in samples:
        cost = 0.0
        for other in samples:
            if other is ref:
                continue
            fit = align(
                other.landmarks, other.aspect, ref.landmarks, ref.aspect, slot, False, prior
            )
            cost += fit.rms if np.isfinite(fit.rms) else 1.0
        if cost < best_cost:
            best, best_cost = ref, cost
    return best


def write_csv(path: Path, rows: list[dict], extra: list[str]) -> None:
    if not rows:
        return
    columns = [c for c in rows[0] if not c.startswith("res_")]
    for row in rows:
        columns += [c for c in row if c not in columns and not c.startswith("res_")]
    columns += extra
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, restval="")
        writer.writeheader()
        writer.writerows(rows)


def summarize(rows: list[dict], jumps: list[dict], out: Path) -> None:
    counts = {s: sum(r["status"] == s for r in rows) for s in ("good", "review", "poor")}
    rms = [r["rms_pct"] for r in rows if r["rms_pct"] == r["rms_pct"]]  # drop NaN
    print(f"\nstatus: {counts}")
    if rms:
        print(f"rms residual (% body height): median {np.median(rms):.2f}, worst {max(rms):.2f}")
    if jumps:
        values = [j["rms_jump_pct"] for j in jumps]
        worst = max(jumps, key=lambda j: j["rms_jump_pct"])
        print(
            f"consecutive jump (% body height): median {np.median(values):.2f}, "
            f"worst {worst['rms_jump_pct']:.2f} ({worst['from']} -> {worst['to']})"
        )
    print(f"outputs in {out}")


def self_test(folder: Path, slot: str, tta: str, prior: str, copies: int, seed: int = 0):
    """Ground truth for the algorithm alone: each real photo is re-shot virtually with a known
    random similarity (shift, scale, tilt, reframing, JPEG re-encode), then the copy is
    detected and aligned back onto the original. The remaining error is detector plus fit
    error only: no body change, no camera change. Reported in % of body height."""
    detector = RTMPoseDetector(get_settings().models_dir, TTA_PRESETS[tta])
    rng = np.random.default_rng(seed)
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
    print(f"self-test: {len(files)} photos x {copies} copies, {detector.tta.label}, prior {prior}")
    errors = []
    for path in files:
        processed = process_upload(path.read_bytes())
        original = Image.open(io.BytesIO(processed.variants["full"])).convert("RGB")
        h = original.height
        base = detector.detect(np.asarray(original))
        if base is None:
            print(f"  {path.stem}: no person")
            continue
        base_lm = base.to_json()
        aspect = original.width / h
        pts = canonical_points(base_lm, aspect)
        ref_height = body_height(pts)
        names = [n for n in EVAL_POINTS if n in pts and pts[n][2] >= MIN_SCORE]
        # The copy is drawn on a canvas larger than the photo, so the body never leaves the
        # frame: a body cut by the edge makes the model invent the missing part, which
        # measures the framing, not the algorithm (seen on tightly framed side photos).
        cw, ch = round(original.width * 1.3), round(h * 1.3)
        for _ in range(copies):
            scale = rng.uniform(0.85, 1.15)
            rot = np.radians(rng.uniform(-3, 3))
            # Known map, in pixels: original -> copy, about the centers, plus a shift.
            shift = rng.uniform(-0.04, 0.04, 2) * h
            c, s = np.cos(rot) * scale, np.sin(rot) * scale
            linear = np.array([[c, -s], [s, c]])
            src_center = np.array([original.width - 1, h - 1]) / 2
            dst_center = np.array([cw - 1, ch - 1]) / 2
            truth_px = np.hstack([linear, (dst_center + shift - linear @ src_center)[:, None]])
            copy = original.transform(
                (cw, ch),
                Image.Transform.AFFINE,
                pillow_affine_data(invert(truth_px)),
                resample=Image.Resampling.BICUBIC,
                fillcolor=(235, 235, 235),
            )
            buffer = io.BytesIO()
            copy.save(buffer, "JPEG", quality=90)
            copy = Image.open(buffer).convert("RGB")
            result = detector.detect(np.asarray(copy))
            if result is None:
                errors.append(np.nan)
                continue
            fit = align(result.to_json(), cw / ch, base_lm, aspect, slot, False, PRIORS[prior])
            p = np.array([pts[n][:2] for n in names])
            # Original canonical -> pixels -> copy pixels -> copy canonical -> fit back.
            to_copy = compose(pixel_to_canonical(ch), compose(truth_px, canonical_to_pixel(h)))
            back = apply(fit.transform.matrix, apply(to_copy, p))
            err = np.linalg.norm(back - p, axis=1) / ref_height
            errors.append(float(np.sqrt(np.mean(err**2))) * 100)
        recent = errors[-copies:]
        print(f"  {path.stem}: " + ", ".join(f"{e:.3f}%" for e in recent))
    values = np.array([e for e in errors if np.isfinite(e)])
    print(
        f"\nalgorithm error (% body height): median {np.median(values):.3f}, "
        f"p90 {np.percentile(values, 90):.3f}, worst {values.max():.3f}, "
        f"failures {int(np.sum(~np.isfinite(errors)))}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--slot", choices=("front", "back", "side", "bonus"))
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--reference", help="file stem of the reference photo, or 'medoid' (default: first)"
    )
    parser.add_argument("--prior", choices=sorted(PRIORS), default="default")
    parser.add_argument("--tta", choices=sorted(TTA_PRESETS), default="default")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument(
        "--self-test",
        type=int,
        metavar="N",
        help="measure the algorithm alone on N synthetic re-shots of each photo",
    )
    args = parser.parse_args()
    slot = args.slot or args.folder.name
    if slot not in ("front", "back", "side", "bonus"):
        sys.exit("Use --slot, or name the folder after the slot (front, back, side, bonus)")
    if args.self_test:
        self_test(args.folder, slot, args.tta, args.prior, args.self_test)
        return
    out = args.out or Path("lab_output") / f"{slot}-{args.tta}-{args.prior}"
    run(args.folder, slot, out, args.reference, args.tta, not args.no_cache, args.prior)


if __name__ == "__main__":
    main()
