"""Personal backup and restore.

The export ZIP (GET /api/export) holds every photo at full size, entries.csv for people and
flex-backup.json for Flex: the profile, every entry with its numbers, and per photo its
slot, detected and corrected joints, reference choice and manual adjustment. Restoring that
ZIP (POST /api/imports/restore) rebuilds the account on this or another server, without
running the pose model again: alignment is back as soon as the files are written.

Restoring merges: an entry that already exists (same day; with several entries on a day,
the same rank) keeps its values and photos, and only gets what it lacks (empty numbers,
free slots). Running a restore twice changes nothing.
"""

import io
import json
import logging
import math
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import PurePosixPath

from fastapi import HTTPException, UploadFile, status
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import __version__, alignment_service, storage
from app.config import get_settings
from app.db import get_sessionmaker
from app.imaging import VARIANTS, InvalidImage, process_upload
from app.models import AlignStatus, Entry, Photo, ReminderInterval, Slot, User, WeightUnit
from app.schemas import CONDITIONS, MEASUREMENT_RANGES, MEASUREMENTS, PHASES, clean_bonus_label

log = logging.getLogger(__name__)
MANIFEST = "flex-backup.json"
FORMAT = "flex-backup"
FORMAT_VERSION = 1
CHUNK = 1024 * 1024
ENTRY_NUMBERS = ("weight_kg", "body_fat_pct", *MEASUREMENTS)


# --- Export side ---


def entry_record(entry: Entry, photo_files: dict[int, str]) -> dict:
    """One entry of the manifest; photo_files maps photo id -> file name in the ZIP."""
    photos = []
    for photo in entry.photos:
        name = photo_files.get(photo.id)
        if name is None:
            continue
        record = {
            "file": name,
            "slot": photo.slot.value,
            "bonus_label": photo.bonus_label,
            "exif_taken_at": photo.exif_taken_at.isoformat() if photo.exif_taken_at else None,
            "landmarks": photo.landmarks,
            "is_reference": photo.is_reference,
        }
        # A manual adjustment only means something against the reference it was made on.
        against = photo_files.get(photo.adj_reference_id) if photo.adj_reference_id else None
        if against:
            record["adjust"] = {
                "dx": photo.adj_dx,
                "dy": photo.adj_dy,
                "scale": photo.adj_scale,
                "rot": photo.adj_rot,
                "against": against,
            }
        photos.append(record)
    return {
        "taken_on": entry.taken_on.isoformat(),
        **{name: getattr(entry, name) for name in ENTRY_NUMBERS},
        "phase": entry.phase,
        "conditions": entry.conditions,
        "note": entry.note,
        "photos": photos,
    }


def manifest(user: User, entries: list[dict]) -> str:
    return json.dumps(
        {
            "format": FORMAT,
            "version": FORMAT_VERSION,
            "app_version": __version__,
            "exported_at": datetime.now().isoformat(timespec="seconds"),
            "profile": {
                "weight_unit": user.weight_unit.value,
                "reminder_interval": user.reminder_interval.value,
                "show_bonus": user.show_bonus,
                "height_cm": user.height_cm,
            },
            "entries": entries,
        },
        indent=1,
    )


# --- Restore jobs (in memory: one process serves the API) ---


@dataclass
class RestoreJob:
    id: str
    user_id: int
    state: str = "running"  # running, done, failed
    total: int = 0
    done: int = 0
    created_entries: int = 0
    updated_entries: int = 0
    photos: int = 0
    skipped: list[str] = field(default_factory=list)
    error: str | None = None
    finished_at: float | None = None


_jobs: dict[str, RestoreJob] = {}
_lock = threading.Lock()
KEEP_FINISHED = 3600  # seconds


def get_job(job_id: str, user_id: int) -> RestoreJob | None:
    job = _jobs.get(job_id)
    return job if job is not None and job.user_id == user_id else None


def _forget_old() -> None:
    now = time.monotonic()
    for job_id, job in list(_jobs.items()):
        if job.finished_at is not None and now - job.finished_at > KEEP_FINISHED:
            _jobs.pop(job_id, None)


def _bad(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)


def read_manifest(archive: zipfile.ZipFile) -> dict:
    try:
        info = archive.getinfo(MANIFEST)
    except KeyError:
        raise _bad(
            "This ZIP is not a Flex backup (no flex-backup.json). To add photos from "
            "another app, use Import instead."
        ) from None
    if info.file_size > 64 * CHUNK:
        raise _bad("The backup's manifest is too large")
    try:
        data = json.loads(archive.read(MANIFEST))
    except (ValueError, UnicodeDecodeError):
        raise _bad("The backup's manifest is not readable") from None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise _bad("This ZIP is not a Flex backup")
    if not isinstance(data.get("version"), int) or data["version"] > FORMAT_VERSION:
        raise _bad("This backup comes from a newer version of Flex: update this server first")
    if not isinstance(data.get("entries"), list):
        raise _bad("The backup's manifest has no entries")
    return data


def start(db: Session, user: User, upload: UploadFile) -> RestoreJob:
    """Store the uploaded backup, check its manifest, and restore it in a thread."""
    settings = get_settings()
    with _lock:
        _forget_old()
        if any(j.user_id == user.id and j.state == "running" for j in _jobs.values()):
            raise HTTPException(status.HTTP_409_CONFLICT, "A restore is already running")
        job = RestoreJob(id=str(uuid.uuid4()), user_id=user.id)
        _jobs[job.id] = job
    path = settings.imports_dir / str(user.id) / f"restore-{job.id}.zip"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        limit, size = settings.max_import_mb * CHUNK, 0
        with path.open("wb") as out:
            while chunk := upload.file.read(CHUNK):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(
                        status.HTTP_413_CONTENT_TOO_LARGE,
                        f"The backup is larger than {settings.max_import_mb} MB",
                    )
                out.write(chunk)
        try:
            with zipfile.ZipFile(path) as archive:
                data = read_manifest(archive)
        except zipfile.BadZipFile:
            raise _bad("Not a ZIP archive") from None
    except BaseException:
        path.unlink(missing_ok=True)
        _jobs.pop(job.id, None)
        raise
    job.total = sum(len(e.get("photos") or []) for e in data["entries"] if isinstance(e, dict))
    threading.Thread(
        target=_run, args=(job, path), name=f"flex-restore-{job.id[:8]}", daemon=True
    ).start()
    return job


def _run(job: RestoreJob, path) -> None:
    try:
        with get_sessionmaker()() as db, zipfile.ZipFile(path) as archive:
            restore_archive(db, job, archive)
        job.state = "done"
    except Exception as exc:
        log.exception("Restore %s failed", job.id)
        job.state, job.error = "failed", str(exc)[:200] or "Restore failed"
    finally:
        job.finished_at = time.monotonic()
        path.unlink(missing_ok=True)


# --- Restore itself ---


def _number(value, low: float, high: float) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if low < value < high else None


NUMBER_RANGES = {
    "weight_kg": (0, 700),
    "body_fat_pct": (0, 100),
    **MEASUREMENT_RANGES,
}


def _landmarks(value) -> dict | None:
    """Joints from the manifest, if they have the stored shape: {"points": {name: [x, y,
    score, spread]}, ...} with finite numbers (backups from before 0.8 have no spread).
    Anything else is dropped and the photo is detected again."""
    if not isinstance(value, dict) or not isinstance(value.get("points"), dict):
        return None
    for point in value["points"].values():
        if not (
            isinstance(point, list)
            and len(point) in (3, 4)
            and all(
                isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)
                for v in point
            )
        ):
            return None
    edited = value.get("edited", [])
    if not isinstance(edited, list) or not all(isinstance(n, str) for n in edited):
        return None
    return value


def _store_file(user_id: int, data: bytes):
    """Variants of a restored photo. The full size from a Flex export is already a clean
    JPEG (no metadata, sRGB, at most VARIANTS["full"] px): it is kept byte for byte instead
    of being compressed a second time."""
    processed = process_upload(data)
    with Image.open(io.BytesIO(data)) as image:
        clean = (
            image.format == "JPEG"
            and not image.info.get("exif")
            and not image.info.get("icc_profile")
            and max(image.size) <= VARIANTS["full"]
            and image.size == (processed.width, processed.height)
        )
    if clean:
        processed.variants["full"] = data
    return processed, storage.save_variants(user_id, processed.variants)


def _apply_profile(user: User, profile) -> None:
    """Only into a fresh account: an existing one keeps its own settings."""
    if not isinstance(profile, dict):
        return
    if profile.get("weight_unit") in WeightUnit.__members__:
        user.weight_unit = WeightUnit(profile["weight_unit"])
    if profile.get("reminder_interval") in ReminderInterval.__members__:
        user.reminder_interval = ReminderInterval(profile["reminder_interval"])
    if isinstance(profile.get("show_bonus"), bool):
        user.show_bonus = profile["show_bonus"]
    if (height := _number(profile.get("height_cm"), 50, 272)) is not None:
        user.height_cm = height


def restore_archive(db: Session, job: RestoreJob, archive: zipfile.ZipFile) -> None:
    data = read_manifest(archive)
    user = db.get(User, job.user_id)
    if user is None:
        raise RuntimeError("The account was deleted")
    max_bytes = get_settings().max_upload_mb * CHUNK
    fresh = not db.scalar(select(Entry.id).where(Entry.user_id == user.id).limit(1))
    if fresh:
        _apply_profile(user, data.get("profile"))

    restored: dict[str, Photo] = {}  # file name in the ZIP -> new photo
    seen_days: dict[date, int] = {}  # the n-th entry of a day matches the n-th one here
    adjustments: list[tuple[Photo, dict]] = []
    to_detect: list[Photo] = []
    for record in data["entries"]:
        if not isinstance(record, dict):
            continue
        try:
            day = date.fromisoformat(str(record.get("taken_on")))
        except ValueError:
            job.skipped.append(f"an entry with no valid date ({record.get('taken_on')!r})")
            continue
        nth = seen_days.get(day, 0)
        seen_days[day] = nth + 1
        entry = db.scalar(
            select(Entry)
            .where(Entry.user_id == user.id, Entry.taken_on == day)
            .order_by(Entry.id)
            .offset(nth)
            .limit(1)
        )
        created = entry is None
        if created:
            entry = Entry(user_id=user.id, taken_on=day)
            db.add(entry)
        changed = created
        for name, (low, high) in NUMBER_RANGES.items():
            value = _number(record.get(name), low, high)
            if value is not None and getattr(entry, name) is None:
                setattr(entry, name, value)
                changed = True
        if record.get("phase") in PHASES and entry.phase is None:
            entry.phase, changed = record["phase"], True
        if record.get("conditions") in CONDITIONS and entry.conditions is None:
            entry.conditions, changed = record["conditions"], True
        if isinstance(record.get("note"), str) and record["note"] and not entry.note:
            entry.note, changed = record["note"][:2000], True

        taken = {p.slot for p in entry.photos}  # one photo per slot and entry
        for item in record.get("photos") or []:
            job.done += 1
            if not isinstance(item, dict):
                continue
            name = str(item.get("file") or "")
            try:
                slot = Slot(item.get("slot"))
            except ValueError:
                job.skipped.append(f"{name or 'a photo'}: unknown slot")
                continue
            label = clean_bonus_label(item.get("bonus_label")) if slot == Slot.bonus else None
            if slot in taken:
                job.skipped.append(f"{day.isoformat()} {slot.value}: already has a photo")
                continue
            member = PurePosixPath(name)
            if member.is_absolute() or ".." in member.parts:
                job.skipped.append(f"{name}: not a valid path")
                continue
            try:
                with archive.open(name) as stream:
                    raw = stream.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    raise InvalidImage("larger than the upload limit")
                processed, file_id = _store_file(user.id, raw)
            except KeyError:
                job.skipped.append(f"{name}: missing from the ZIP")
                continue
            except InvalidImage as exc:
                job.skipped.append(f"{name}: {exc}")
                continue
            landmarks = _landmarks(item.get("landmarks"))
            try:
                taken_at = datetime.fromisoformat(item["exif_taken_at"])
            except (KeyError, TypeError, ValueError):
                taken_at = processed.taken_at
            photo = Photo(
                slot=slot,
                bonus_label=label,
                file_id=file_id,
                width=processed.width,
                height=processed.height,
                exif_taken_at=taken_at,
                landmarks=landmarks,
                facing=alignment_service.facing(landmarks["points"])
                if slot == Slot.side and landmarks
                else None,
                align_status=AlignStatus.pending,
                is_reference=False,
            )
            entry.photos.append(photo)
            taken.add(slot)
            restored[name] = photo
            job.photos += 1
            changed = True
            if landmarks is None:
                to_detect.append(photo)
            if item.get("is_reference") is True:
                photo.is_reference = True  # checked against existing references below
            if isinstance(item.get("adjust"), dict):
                adjustments.append((photo, item["adjust"]))
        db.flush()
        db.commit()  # one entry at a time: a failure later keeps what is done
        if changed:
            if created:
                job.created_entries += 1
            else:
                job.updated_entries += 1

    _settle_references(db, user.id, list(restored.values()))
    db.flush()
    for photo, adjust in adjustments:
        against = restored.get(str(adjust.get("against")))
        # The ranges the API accepts (schemas.AdjustIn), so a restored adjustment can be
        # edited and saved again.
        values = [
            _number(adjust.get(k), low, high)
            for k, (low, high) in (
                ("dx", (-1.001, 1.001)),
                ("dy", (-1.001, 1.001)),
                ("scale", (0.499, 2.001)),
                ("rot", (-45.001, 45.001)),
            )
        ]
        if against is None or not against.is_reference or None in values:
            continue
        photo.adj_dx, photo.adj_dy, photo.adj_scale, photo.adj_rot = values
        photo.adj_reference_id = against.id
    db.commit()

    for slot, label in {alignment_service.slot_key(p) for p in restored.values()}:
        alignment_service.realign_slot(db, user.id, slot, label)
    db.commit()
    if to_detect:
        alignment_service.detect_photos_task([p.id for p in to_detect], user.id)


def _settle_references(db: Session, user_id: int, restored: list[Photo]) -> None:
    """A restored reference stays one only if its timeline had no reference yet."""
    for photo in restored:
        if not photo.is_reference:
            continue
        slot, label = alignment_service.slot_key(photo)
        others = alignment_service.slot_photos(db, user_id, slot, label)
        if any(p.is_reference and p is not photo for p in others):
            photo.is_reference = False
