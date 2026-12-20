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
from PIL import Image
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
CARD_HEIGHT = 1300  # photo height rendered for an animated card frame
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


# Short English months, fixed so the locale of the server never changes the captions.
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def day_text(day: date) -> str:
    """'15 May 2026', '20 Dec 2026': the same short form everywhere, so a range never mixes."""
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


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


SHEET_MAX = 120
SLOT_NAMES = {"front": "Front", "back": "Back", "side": "Side", "bonus": "Extra"}


def sheet_layout(count: int, columns: int | None = None) -> tuple[int, int]:
    """(columns, photo height). By default one row up to 6 photos, then balanced rows of up
    to 6; a long sheet can ask for its number of columns. Smaller photos as the sheet grows,
    so it stays a reasonable file (under about 8000 px wide)."""
    if columns is None:
        rows = -(-count // 6)
        columns = -(-count // rows)
    columns = max(1, min(columns, count, 12))
    height = COMPARE_HEIGHT if count <= 4 else 900 if count <= 12 else 640 if count <= 36 else 480
    height = min(height, int(8000 / columns / 0.6))
    return columns, height


def colour_target_for(db: Session, user: User, photos: list[Photo], look: render.Look):
    """The common colour target, with the photos' own stats measured, when evening."""
    if not look.even_colours:
        return None
    ensure_colour_stats(db, user.id, photos)
    return colour_target(db, user.id)


def metrics_text(entry: Entry, user: User) -> str:
    parts = []
    if entry.weight_kg is not None:
        parts.append(_weight(entry.weight_kg, user))
    if entry.body_fat_pct is not None:
        parts.append(f"{entry.body_fat_pct:.1f}% body fat")
    return " · ".join(parts)


def _weight(kg: float, user: User, signed: bool = False) -> str:
    value, unit = (kg * LB_PER_KG, "lb") if user.weight_unit == WeightUnit.lb else (kg, "kg")
    text = f"{value:+.1f} {unit}" if signed else f"{value:.1f} {unit}"
    return text.replace("-", "−")


def panels_for(
    photos: list[Photo], reference: Photo | None, user: User, look: render.Look, height: int, target
) -> list[render.Panel]:
    """One captioned panel per photo; from the second one on, the weight change since the
    first photo of the sheet."""
    first = next((p.entry.weight_kg for p in photos if p.entry.weight_kg is not None), None)
    panels = []
    for i, photo in enumerate(photos):
        kg = photo.entry.weight_kg
        delta = (
            _weight(kg - first, user, signed=True)
            if i and kg is not None and first is not None
            else ""
        )
        panels.append(
            render.Panel(
                aligned_frame(photo, reference, user, look, height, target),
                day_text(photo.entry.taken_on),
                metrics_text(photo.entry, user),
                delta,
            )
        )
    return panels


def footer_text(photos: list[Photo]) -> str:
    first, last = photos[0].entry.taken_on, photos[-1].entry.taken_on
    span = f"{day_text(first)} – {day_text(last)}" if first != last else day_text(first)
    sessions = f"{len(photos)} sessions" if len(photos) > 1 else "1 session"
    return f"{SLOT_NAMES.get(photos[0].slot.value, photos[0].slot.value)} · {sessions} · {span}"


def sheet_png(
    db: Session, user: User, photos: list[Photo], look: render.Look, columns: int | None = None
) -> bytes:
    """Aligned photos of one timeline side by side, in the given order, with date, weight
    and change under each and a footer. Two photos make the before/after image."""
    if len({slot_key(p) for p in photos}) != 1:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "All photos must be the same slot"
        )
    if not 2 <= len(photos) <= SHEET_MAX:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Choose 2 to {SHEET_MAX} photos"
        )
    _, reference = timeline_of(db, user, photos[0])
    columns, height = sheet_layout(len(photos), columns)
    target = colour_target_for(db, user, photos, look)
    panels = panels_for(photos, reference, user, look, height, target)
    out = io.BytesIO()
    render.sheet(panels, columns, footer_text(photos)).save(out, "PNG", optimize=True)
    return out.getvalue()


GRID_MAX_ENTRIES = 12
GRID_DEFAULT_WIDTH = 1600
GRID_MAX_HEIGHT_RATIO = 1.0
CONDITION_NAMES = {
    "morning_fasted": "Morning, fasted",
    "post_workout": "After a workout",
    "other": "Other conditions",
}
CM_PER_IN = 2.54


def _length(cm: float, user: User) -> str:
    if user.weight_unit == WeightUnit.lb:
        return f"{cm / CM_PER_IN:.1f} in"
    return f"{cm:.1f} cm"


def grid_captions(entry: Entry, user: User) -> list[str]:
    """Date; weight and waist; conditions (lines left out when empty, the date kept)."""
    numbers = []
    if entry.weight_kg is not None:
        numbers.append(_weight(entry.weight_kg, user))
    if entry.waist_cm is not None:
        numbers.append(f"waist {_length(entry.waist_cm, user)}")
    lines = [day_text(entry.taken_on), " · ".join(numbers)]
    if entry.conditions:
        lines.append(CONDITION_NAMES.get(entry.conditions, entry.conditions))
    return lines


def grid_png(
    db: Session,
    user: User,
    entries: list[Entry],
    slots: list[Slot],
    look: render.Look,
    max_width: int = GRID_DEFAULT_WIDTH,
) -> bytes:
    """Several slots of several sessions in one image: a row per slot, a column per session
    (oldest first), each photo aligned in its timeline and cut to the display frame, with
    date, weight, waist and conditions under each column. At most max_width pixels wide, so
    it stays cheap to read as an image."""
    entries = sorted(entries, key=lambda e: (e.taken_on, e.id))
    photo_of = {(e.id, p.slot): p for e in entries for p in e.photos}
    # One reference (and display frame) per timeline: the frame decides the cell shape.
    references: dict[tuple, Photo | None] = {}

    def reference(photo: Photo) -> Photo | None:
        key = slot_key(photo)
        if key not in references:
            references[key] = timeline_of(db, user, photo)[1]
        return references[key]

    present = [p for p in photo_of.values() if p.slot in slots]
    if not present:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "These sessions have no photo of these slots"
        )
    frames = [display_frame(reference(p) or p) for p in present]
    aspect = max(w / h for _, _, w, h in frames)
    columns = len(entries)
    # Margins and gaps take about 1/14 of a cell each (render.grid), plus the two outer ones.
    cell_w = int((max_width - 2) / (columns + (columns + 1) / 14))
    cell_w = max(40, min(cell_w, 900))
    cell_h = int(cell_w / aspect)
    # Few sessions make tall cells: the photos together stay within max_width high.
    if len(slots) * cell_h > GRID_MAX_HEIGHT_RATIO * max_width:
        cell_h = int(GRID_MAX_HEIGHT_RATIO * max_width / len(slots))
        cell_w = int(cell_h * aspect)
    target = colour_target_for(db, user, present, look)
    cells = [
        [
            aligned_frame(photo, reference(photo), user, look, cell_h, target)
            if (photo := photo_of.get((e.id, slot))) is not None
            else None
            for e in entries
        ]
        for slot in slots
    ]
    first, last = entries[0].taken_on, entries[-1].taken_on
    span = f"{day_text(first)} – {day_text(last)}" if first != last else day_text(first)
    sessions = f"{columns} sessions" if columns > 1 else "1 session"
    image = render.grid(
        cells,
        [SLOT_NAMES.get(s.value, s.value) for s in slots],
        [grid_captions(e, user) for e in entries],
        (cell_w, cell_h),
        f"{sessions} · {span}",
    )
    if image.width > max_width:
        image = image.resize(
            (max_width, round(image.height * max_width / image.width)), Image.Resampling.LANCZOS
        )
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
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
    top = render.sheet(panels_for([first, last], reference, user, look, COMPARE_HEIGHT, target), 2)

    tiles = [("Sessions", str(len(entries)))]
    weighed = [e for e in entries if e.weight_kg is not None]
    if len(weighed) >= 2:
        tiles.append(("Weight", _weight(weighed[-1].weight_kg - weighed[0].weight_kg, user, True)))
    fat = [e.body_fat_pct for e in entries if e.body_fat_pct is not None]
    if len(fat) >= 2:
        tiles.append(("Body fat", f"{fat[-1] - fat[0]:+.1f} pt".replace("-", "−")))
    waist = [e.waist_cm for e in entries if e.waist_cm is not None]
    if len(waist) >= 2:
        change = waist[-1] - waist[0]
        text = (
            f"{change / 2.54:+.1f} in" if user.weight_unit == WeightUnit.lb else f"{change:+.1f} cm"
        )
        tiles.append(("Waist", text.replace("-", "−")))

    series: list[tuple[float, float]] = []
    labels = ("", "")
    if len(weighed) >= 2:
        t0, t1 = weighed[0].taken_on, weighed[-1].taken_on
        days = max(1, (t1 - t0).days)
        low = min(e.weight_kg for e in weighed)
        span = (max(e.weight_kg for e in weighed) - low) or 1.0
        series = [
            ((e.taken_on - t0).days / days, 0.1 + 0.8 * (e.weight_kg - low) / span) for e in weighed
        ]
        labels = (_weight(weighed[0].weight_kg, user), _weight(weighed[-1].weight_kg, user))
    subtitle = (
        f"{SLOT_NAMES.get(slot.value, slot.value)} · "
        f"{day_text(first.entry.taken_on)} – {day_text(last.entry.taken_on)}"
    )
    out = io.BytesIO()
    render.recap(top, f"{year} in review", subtitle, tiles[:4], series, labels).save(
        out, "PNG", optimize=True
    )
    return out.getvalue()


def cached_sheet_png(
    db: Session,
    user: User,
    photos: list[Photo],
    look: render.Look,
    salt: str,
    columns: int | None = None,
) -> bytes:
    """sheet_png for public share links, cached on disk: every view of a link would
    otherwise re-render up to 36 full-size photos. The key holds everything that changes
    the pixels, so an edit (photo, alignment, weight, face points) renders a new file."""
    _, reference = timeline_of(db, user, photos[0])
    key_data = {
        "salt": salt,
        "columns": columns,
        "design": 2,  # bump when the sheet design changes
        "look": [look.blur_face, look.blur_background, look.even_colours],
        "ref": reference.file_id if reference else None,
        "unit": user.weight_unit.value,
        "photos": [
            [
                p.file_id,
                list(final_matrix(p, reference).reshape(-1)),
                p.entry.weight_kg,
                # The captions: a new date or body fat must not keep serving the old image.
                [day_text(p.entry.taken_on), metrics_text(p.entry, user)],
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
    data = sheet_png(db, user, photos, look, columns)
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(path)
    return data


def compare_png(db: Session, user: User, a: Photo, b: Photo, look: render.Look) -> bytes:
    return sheet_png(db, user, [a, b], look)


def _signed(value: float, unit: str) -> str:
    return f"{value:+.1f} {unit}".replace("-", "−")


def social_png(
    db: Session, user: User, a: Photo, b: Photo, look: render.Look, kind: str = "story"
) -> bytes:
    """Before/after card for Instagram: a story (1080x1920) or a post (1080x1350)."""
    if slot_key(a) != slot_key(b):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Both photos must be the same slot"
        )
    if (a.entry.taken_on, a.entry.id) > (b.entry.taken_on, b.entry.id):
        a, b = b, a
    _, reference = timeline_of(db, user, a)
    target = colour_target_for(db, user, [a, b], look)
    height = 1100 if kind == "story" else 760
    before, after = (aligned_frame(p, reference, user, look, height, target) for p in (a, b))
    headline, tiles = change_summary(a.entry, b.entry, user)
    subtitle = f"{day_text(a.entry.taken_on)} – {day_text(b.entry.taken_on)}"
    card = render.social(
        before,
        after,
        (day_text(a.entry.taken_on), day_text(b.entry.taken_on)),
        headline,
        subtitle,
        tiles,
        kind,
    )
    out = io.BytesIO()
    card.save(out, "PNG", optimize=True)
    return out.getvalue()


def change_summary(ea: Entry, eb: Entry, user: User) -> tuple[str, list[tuple[str, str]]]:
    """The headline of a card (the weight change, else the days) and up to three tiles."""
    days = (eb.taken_on - ea.taken_on).days
    lb = user.weight_unit == WeightUnit.lb
    tiles = []
    headline = f"{days} days" if days != 1 else "1 day"
    if ea.weight_kg is not None and eb.weight_kg is not None:
        change = (eb.weight_kg - ea.weight_kg) * (LB_PER_KG if lb else 1)
        headline = _signed(change, "lb" if lb else "kg")
        tiles.append(("Weight", headline))
    if ea.body_fat_pct is not None and eb.body_fat_pct is not None:
        tiles.append(("Body fat", _signed(eb.body_fat_pct - ea.body_fat_pct, "%")))
    if ea.waist_cm is not None and eb.waist_cm is not None:
        change = (eb.waist_cm - ea.waist_cm) / (2.54 if lb else 1)
        tiles.append(("Waist", _signed(change, "in" if lb else "cm")))
    if len(tiles) < 3 and headline.endswith(("kg", "lb")):
        tiles.append(("Days", str(days)))
    return headline, tiles[:3]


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
    card: str | None = None,
) -> Job:
    """A timelapse video or GIF; with card ("story" or "post"), an animated Instagram card:
    the photos one after the other in the card's layout."""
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
        # The captions: a new date or body fat must not keep serving the old video.
        "lines": [[day_text(p.entry.taken_on), metrics_text(p.entry, user)] for p in photos],
        # Where the blur goes: a corrected face point must not keep serving the old video.
        "faces": [p.landmarks for p in photos] if look.blur_face else None,
        "gains": None,
        "card": card,
        "metrics": [metrics_text(p.entry, user) for p in photos] if card else None,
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
            "lines": [day_text(p.entry.taken_on), metrics_text(p.entry, user)],
            "gains": g,
        }
        for p, g in zip(photos, frame_gains, strict=True)
    ]
    frame = display_frame(reference or photos[0])
    header = None
    if card:
        headline, _ = change_summary(photos[0].entry, photos[-1].entry, user)
        span = f"{day_text(photos[0].entry.taken_on)} – {day_text(photos[-1].entry.taken_on)}"
        header = (card, headline, span)
    threading.Thread(
        target=_render_timelapse,
        args=(job, frames, frame, fmt, seconds, look, header),
        daemon=True,
    ).start()
    return job


def _render_timelapse(
    job: Job,
    frames: list[dict],
    frame: tuple,
    fmt: str,
    seconds: float,
    look: render.Look,
    header: tuple[str, str, str] | None = None,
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
                if header:
                    kind, headline, span = header
                    image = render.render_aligned(source, item["matrix"], frame, CARD_HEIGHT)
                    date, metrics = item["lines"]
                    image = render.social_frame(
                        image, headline, span, date, metrics, (i + 1, len(frames)), kind
                    )
                else:
                    image = render.render_aligned(source, item["matrix"], frame, height)
                    image = render.caption(image, item["lines"], logo=True)
                images.append(image)
                # The last step (encoding) counts as one more frame.
                job.progress = (i + 1) / (len(frames) + 1)
            if header:
                # Linger on the first and, longer, on the last session.
                images = [images[0]] * 2 + images[1:] + [images[-1]] * 4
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
