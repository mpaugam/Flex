"""Before/after image and timelapse rendering, shared by the export routes and share links.

Timelapses run in a background thread (one at a time: they use every core the container
has). Results are cached on disk by a key over the photos, their alignment and the options,
so asking twice for the same video is instant. Files older than a week are removed.
"""

import hashlib
import io
import json
import logging
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import render
from app.alignment_service import (
    colour_target,
    display_frame,
    ensure_colour_stats,
    final_matrix,
    reference_of,
    slot_key,
    slot_photos,
)
from app.colour import gains
from app.config import get_settings
from app.models import Entry, Photo, Slot, User, WeightUnit
from app.schemas import LB_PER_KG

log = logging.getLogger(__name__)

COMPARE_HEIGHT = 1200
GIF_HEIGHT = 720
MP4_HEIGHT = 1080
KEEP_DAYS = 7
_render_lock = threading.Lock()


def exports_dir(user_id: int) -> Path:
    path = get_settings().data_dir / "exports" / str(int(user_id))
    path.mkdir(parents=True, exist_ok=True)
    return path


def prune(user_id: int) -> None:
    cutoff = time.time() - KEEP_DAYS * 86400
    for f in exports_dir(user_id).iterdir():
        if f.stat().st_mtime < cutoff:
            f.unlink(missing_ok=True)


def day_text(day: date) -> str:
    return f"{day.day} {day.strftime('%B %Y')}"


def weight_text(photo: Photo, user: User) -> str:
    kg = photo.entry.weight_kg
    if kg is None:
        return ""
    if user.weight_unit.value == "lb":
        return f"{kg * LB_PER_KG:.1f} lb"
    return f"{kg:.1f} kg"


def timeline_of(db: Session, user: User, photo: Photo) -> tuple[list[Photo], Photo | None]:
    slot, label = slot_key(photo)
    photos = slot_photos(db, user.id, slot, label)
    return photos, reference_of(photos)


def aligned_frame(
    photo: Photo,
    reference: Photo | None,
    user: User,
    look: render.Look,
    height: int,
    target: list[float] | None = None,
):
    try:
        source = render.source_image(photo, user.id, look, gains(photo.colour_stats, target))
    except render.BlurUnavailable as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    frame = display_frame(reference or photo)
    return render.render_aligned(source, final_matrix(photo, reference), frame, height)


SHEET_MAX = 36


def sheet_layout(count: int) -> tuple[int, int]:
    """(columns, photo height): one row up to 6 photos, then balanced rows of up to 6;
    smaller photos as the sheet grows, so it stays a reasonable file."""
    rows = -(-count // 6)
    columns = -(-count // rows)
    height = COMPARE_HEIGHT if count <= 4 else 900 if count <= 12 else 640
    return columns, height


def colour_target_for(db: Session, user: User, photos: list[Photo], look: render.Look):
    """The common colour target, with the photos' own stats measured, when evening."""
    if not look.even_colours:
        return None
    ensure_colour_stats(db, user.id, photos)
    return colour_target(db, user.id)


def sheet_png(db: Session, user: User, photos: list[Photo], look: render.Look) -> bytes:
    """Aligned photos of one timeline side by side, in the given order, with date and weight
    under each. Two photos make the before/after image."""
    if len({slot_key(p) for p in photos}) != 1:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "All photos must be the same slot"
        )
    if not 2 <= len(photos) <= SHEET_MAX:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Choose 2 to {SHEET_MAX} photos"
        )
    _, reference = timeline_of(db, user, photos[0])
    columns, height = sheet_layout(len(photos))
    target = colour_target_for(db, user, photos, look)
    panels = [
        (
            aligned_frame(photo, reference, user, look, height, target),
            [day_text(photo.entry.taken_on), weight_text(photo, user)],
        )
        for photo in photos
    ]
    out = io.BytesIO()
    render.sheet(panels, columns).save(out, "PNG", optimize=True)
    return out.getvalue()


def recap_png(db: Session, user: User, year: int, slot: Slot, look: render.Look) -> bytes:
    """Year in review: the first and last photo of the year in one slot, side by side,
    with the number of sessions, the changes over the year and a weight curve."""
    entries = list(
        db.scalars(
            select(Entry)
            .where(
                Entry.user_id == user.id,
                Entry.taken_on >= date(year, 1, 1),
                Entry.taken_on <= date(year, 12, 31),
            )
            .order_by(Entry.taken_on, Entry.id)
        )
    )
    photos = [p for e in entries for p in e.photos if p.slot == slot and not p.bonus_label]
    if len(photos) < 2:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"{year} needs at least two {slot.value} photos for a review",
        )
    first, last = photos[0], photos[-1]
    _, reference = timeline_of(db, user, first)
    target = colour_target_for(db, user, [first, last], look)
    panels = [
        (
            aligned_frame(p, reference, user, look, COMPARE_HEIGHT, target),
            [day_text(p.entry.taken_on), weight_text(p, user)],
        )
        for p in (first, last)
    ]
    top = render.sheet(panels, 2)

    stats = [f"{len(entries)} sessions · {(last.entry.taken_on - first.entry.taken_on).days} days"]
    weighed = [e for e in entries if e.weight_kg is not None]
    if len(weighed) >= 2:
        delta = weighed[-1].weight_kg - weighed[0].weight_kg
        if user.weight_unit == WeightUnit.lb:
            stats.append(f"Weight {delta * LB_PER_KG:+.1f} lb")
        else:
            stats.append(f"Weight {delta:+.1f} kg")
    fat = [e.body_fat_pct for e in entries if e.body_fat_pct is not None]
    if len(fat) >= 2:
        stats.append(f"Body fat {fat[-1] - fat[0]:+.1f} points")
    waist = [e.waist_cm for e in entries if e.waist_cm is not None]
    if len(waist) >= 2:
        change = waist[-1] - waist[0]
        if user.weight_unit == WeightUnit.lb:
            stats.append(f"Waist {change / 2.54:+.1f} in")
        else:
            stats.append(f"Waist {change:+.1f} cm")

    series: list[tuple[float, float]] = []
    if len(weighed) >= 2:
        start = date(year, 1, 1)
        low = min(e.weight_kg for e in weighed)
        span = (max(e.weight_kg for e in weighed) - low) or 1.0
        series = [((e.taken_on - start).days / 365, (e.weight_kg - low) / span) for e in weighed]
    out = io.BytesIO()
    render.recap(top, f"{year} in review", stats, series).save(out, "PNG", optimize=True)
    return out.getvalue()


def cached_sheet_png(
    db: Session, user: User, photos: list[Photo], look: render.Look, salt: str
) -> bytes:
    """sheet_png for public share links, cached on disk: every view of a link would
    otherwise re-render up to 36 full-size photos. The key holds everything that changes
    the pixels, so an edit (photo, alignment, weight, face points) renders a new file."""
    _, reference = timeline_of(db, user, photos[0])
    key_data = {
        "salt": salt,
        "look": [look.blur_face, look.blur_background, look.even_colours],
        "ref": reference.file_id if reference else None,
        "unit": user.weight_unit.value,
        "photos": [
            [
                p.file_id,
                list(final_matrix(p, reference).reshape(-1)),
                p.entry.weight_kg,
                p.landmarks if look.blur_face else None,
                p.colour_stats if look.even_colours else None,
            ]
            for p in photos
        ],
    }
    key = hashlib.sha256(json.dumps(key_data, sort_keys=True, default=str).encode()).hexdigest()
    prune(user.id)
    path = exports_dir(user.id) / f"share-{key[:24]}.png"
    if path.exists():
        return path.read_bytes()
    data = sheet_png(db, user, photos, look)
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(path)
    return data


def compare_png(db: Session, user: User, a: Photo, b: Photo, look: render.Look) -> bytes:
    return sheet_png(db, user, [a, b], look)


# --- Timelapse jobs ---


@dataclass
class Job:
    id: str
    user_id: int
    path: Path
    status: str = "pending"  # pending, running, done, failed
    progress: float = 0.0
    error: str | None = None
    created: float = field(default_factory=time.time)


_jobs: dict[str, Job] = {}
JOB_TTL = 3600  # seconds a finished job stays pollable


def _forget_old_jobs() -> None:
    """Every public view of a timelapse share creates a job: drop the finished old ones."""
    cutoff = time.time() - JOB_TTL
    for job_id, job in list(_jobs.items()):
        if job.status in ("done", "failed") and job.created < cutoff:
            _jobs.pop(job_id, None)


def timelapse_photos(
    db: Session, user: User, slot: Slot, label: str | None, start: date | None, end: date | None
) -> tuple[list[Photo], Photo | None]:
    photos = slot_photos(db, user.id, slot, label.lower() if label else None)
    reference = reference_of(photos)
    chosen = [
        p
        for p in photos
        if (start is None or p.entry.taken_on >= start) and (end is None or p.entry.taken_on <= end)
    ]
    if len(chosen) < 2:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "A timelapse needs at least two photos"
        )
    return chosen, reference


def start_timelapse(
    db: Session,
    user: User,
    photos: list[Photo],
    reference: Photo | None,
    fmt: str,
    seconds: float,
    look: render.Look,
) -> Job:
    if look.blur_face:
        missing = [p for p in photos if not p.landmarks]
        if missing:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"No body detected on {len(missing)} photo(s), so faces cannot be blurred",
            )
    # Cache key: everything that changes the pixels.
    key_data = {
        "photos": [[p.id, p.file_id, list(final_matrix(p, reference).reshape(-1))] for p in photos],
        "ref": reference.id if reference else None,
        "frame": list(display_frame(reference or photos[0])),
        "fmt": fmt,
        "seconds": seconds,
        "blur": look.blur_face,
        "background": look.blur_background,
        "unit": user.weight_unit.value,
        "weights": [p.entry.weight_kg for p in photos],
        # Where the blur goes: a corrected face point must not keep serving the old video.
        "faces": [p.landmarks for p in photos] if look.blur_face else None,
        "gains": None,
    }
    target = colour_target_for(db, user, photos, look)
    frame_gains = [gains(p.colour_stats, target) for p in photos]
    if look.even_colours:
        key_data["gains"] = frame_gains
    key = hashlib.sha256(json.dumps(key_data, sort_keys=True, default=str).encode()).hexdigest()[
        :24
    ]
    prune(user.id)
    path = exports_dir(user.id) / f"timelapse-{key}.{fmt}"
    # The same video already rendering (several viewers of a share link, or a double
    # click): follow that job instead of rendering it twice.
    _forget_old_jobs()
    for running in _jobs.values():
        if running.path == path and running.status in ("pending", "running"):
            return running
    job = Job(id=str(uuid.uuid4()), user_id=user.id, path=path)
    _jobs[job.id] = job
    if path.exists():
        job.status, job.progress = "done", 1.0
        return job

    # Everything the thread needs, detached from the database session.
    frames = [
        {
            "file_id": p.file_id,
            "landmarks": p.landmarks,
            "matrix": final_matrix(p, reference),
            "lines": [day_text(p.entry.taken_on), weight_text(p, user)],
            "gains": g,
        }
        for p, g in zip(photos, frame_gains, strict=True)
    ]
    frame = display_frame(reference or photos[0])
    threading.Thread(
        target=_render_timelapse, args=(job, frames, frame, fmt, seconds, look), daemon=True
    ).start()
    return job


def _render_timelapse(
    job: Job, frames: list[dict], frame: tuple, fmt: str, seconds: float, look: render.Look
):
    from PIL import Image

    from app import storage

    tmp = job.path.with_suffix(".part")
    try:
        with _render_lock:
            job.status = "running"
            height = GIF_HEIGHT if fmt == "gif" else MP4_HEIGHT
            images = []
            for i, item in enumerate(frames):
                source = Image.open(
                    storage.variant_path(job.user_id, item["file_id"], "full")
                ).convert("RGB")
                mask = None
                if look.blur_background:
                    mask_path = storage.variant_path(job.user_id, item["file_id"], "mask")
                    if not mask_path.exists() and item["landmarks"]:
                        from app.alignment_service import write_mask

                        write_mask(job.user_id, item["file_id"], item["landmarks"])
                    mask = Image.open(mask_path) if mask_path.exists() else None
                source = render.styled(source, item["landmarks"], look, item["gains"], mask)
                image = render.render_aligned(source, item["matrix"], frame, height)
                image = render.caption(image, item["lines"], logo=True)
                images.append(image)
                job.progress = (i + 1) / (len(frames) + 1)
            if fmt == "gif":
                images[0].save(
                    tmp,
                    "GIF",
                    save_all=True,
                    append_images=images[1:],
                    duration=round(1000 * seconds),
                    loop=0,
                    optimize=True,
                )
            else:
                _encode_mp4(images, seconds, tmp)
            tmp.replace(job.path)
            job.status, job.progress = "done", 1.0
    except Exception as exc:
        log.exception("Timelapse %s failed", job.id)
        job.status, job.error = "failed", str(exc)[:200]
        tmp.unlink(missing_ok=True)


MP4_FPS = 10  # each photo is repeated to last its time: players dislike very low rates


def _encode_mp4(images, seconds: float, out: Path) -> None:
    import imageio_ffmpeg

    width, height = images[0].size
    width, height = width - width % 2, height - height % 2  # yuv420p needs even sizes
    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}",
        "-r", str(MP4_FPS),
        "-i", "-",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-crf", "20",
        "-movflags", "+faststart",
        "-f", "mp4",
        str(out),
    ]  # fmt: skip
    process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)  # noqa: S603
    repeat = max(1, round(seconds * MP4_FPS))
    for image in images:
        data = image.crop((0, 0, width, height)).tobytes()
        for _ in range(repeat):
            process.stdin.write(data)
    process.stdin.close()
    if process.wait() != 0:
        raise RuntimeError(process.stderr.read().decode(errors="replace")[-200:])


def get_job(job_id: str, user_id: int) -> Job:
    job = _jobs.get(job_id)
    if job is None or job.user_id != user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Export not found")
    return job
