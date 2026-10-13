"""Archive import: a ZIP of photos is unpacked, every photo processed like an upload and
detected, then the user looks at each photo and chooses its slot (front, back, side,
extra, or skip). The app never chooses for them. Sorted photos become entries grouped by
capture date.

Safety: the archive is streamed to disk with a size cap, its members are checked before
anything is read (count, extension, uncompressed size, compression ratio against zip
bombs), and member names are never used as paths on disk (no zip slip).
"""

import io
import logging
import re
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path, PurePosixPath

import numpy as np
from fastapi import HTTPException, UploadFile, status
from PIL import Image
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app import alignment_service, storage
from app.alignment.anchors import facing
from app.config import get_settings
from app.db import get_sessionmaker
from app.imaging import InvalidImage, process_upload
from app.models import AlignStatus, Entry, ImportItem, ImportStatus, Photo, Slot, User
from app.schemas import clean_bonus_label

log = logging.getLogger(__name__)

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
MAX_RATIO = 200  # uncompressed / compressed; photos barely compress, bombs compress hugely
STALE_AFTER = timedelta(days=7)
CHUNK = 1 << 20


def archive_path(user_id: int, batch: str) -> Path:
    return get_settings().imports_dir / str(int(user_id)) / f"{uuid.UUID(batch)}.zip"


def _natural_key(name: str):
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", name)]


def _usable_member(info: zipfile.ZipInfo) -> bool:
    path = PurePosixPath(info.filename)
    if info.is_dir() or path.parts[:1] == ("__MACOSX",) or path.name.startswith("."):
        return False
    return path.suffix.lower() in IMAGE_SUFFIXES


def start_import(db: Session, user: User, upload: UploadFile) -> str:
    """Store the archive, check it, and create one pending item per photo."""
    settings = get_settings()
    discard_stale(db, user)
    batch = str(uuid.uuid4())
    target = archive_path(user.id, batch)
    target.parent.mkdir(parents=True, exist_ok=True)
    limit = settings.max_import_mb * CHUNK
    size = 0
    try:
        with target.open("wb") as out:
            while chunk := upload.file.read(CHUNK):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(
                        status.HTTP_413_CONTENT_TOO_LARGE,
                        f"The archive is larger than {settings.max_import_mb} MB",
                    )
                out.write(chunk)
        try:
            archive = zipfile.ZipFile(target)
        except zipfile.BadZipFile:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Not a ZIP archive"
            ) from None
        with archive:
            members = sorted(
                (m for m in archive.infolist() if _usable_member(m)),
                key=lambda m: _natural_key(m.filename),
            )
        if not members:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "No photos found in the archive"
            )
        if len(members) > settings.max_import_files:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Too many photos in the archive (at most {settings.max_import_files})",
            )
    except HTTPException:
        target.unlink(missing_ok=True)
        raise

    max_bytes = settings.max_upload_mb * CHUNK
    for position, member in enumerate(members):
        item = ImportItem(
            user_id=user.id,
            batch=batch,
            position=position,
            original_name=member.filename[-255:],
            status=ImportStatus.pending,
        )
        if member.file_size > max_bytes:
            item.status, item.error = ImportStatus.failed, "Larger than the upload limit"
        elif member.compress_size and member.file_size / member.compress_size > MAX_RATIO:
            item.status, item.error = ImportStatus.failed, "Suspicious compression"
        db.add(item)
    db.commit()
    return batch


def process_batch_task(batch: str, user_id: int) -> None:
    """Background task: process and detect every pending photo, one commit per photo so
    the sorting screen can start before the end."""
    path = archive_path(user_id, batch)
    max_bytes = get_settings().max_upload_mb * CHUNK
    with get_sessionmaker()() as db:
        item_ids = db.scalars(
            select(ImportItem.id)
            .where(ImportItem.batch == batch, ImportItem.status == ImportStatus.pending)
            .order_by(ImportItem.position)
        ).all()
        try:
            archive = zipfile.ZipFile(path)
        except (OSError, zipfile.BadZipFile):
            log.exception("Import archive %s is gone", batch)
            return
        with archive:
            for item_id in item_ids:
                item = db.get(ImportItem, item_id)
                if item is None:
                    continue  # the import was discarded meanwhile
                try:
                    with archive.open(item.original_name) as member:
                        data = member.read(max_bytes + 1)
                    if len(data) > max_bytes:
                        raise InvalidImage("Larger than the upload limit")
                    _process_item(db, item, data)
                except InvalidImage as exc:
                    item.status, item.error = ImportStatus.failed, str(exc)[:255]
                except (KeyError, OSError, zipfile.BadZipFile):
                    item.status, item.error = ImportStatus.failed, "Unreadable in the archive"
                except Exception:
                    log.exception("Import of %s failed", item.original_name)
                    item.status, item.error = ImportStatus.failed, "Processing failed"
                new_file_id = item.file_id
                try:
                    db.commit()
                except StaleDataError:  # discarded while this photo was processed
                    db.rollback()
                    if new_file_id:
                        storage.delete_variants(user_id, new_file_id)
    path.unlink(missing_ok=True)


DATE_IN_NAME = re.compile(r"(?<!\d)((?:19|20)\d{2})[-_.]?(\d{2})[-_.]?(\d{2})(?!\d)")


def date_from_name(name: str) -> datetime | None:
    """Capture date written in a file or folder name, for photos without EXIF (exports
    from other apps, messaging apps): PXL_20231015_140035811.jpg, IMG-20240211-WA0003.jpg,
    2024-02-11/front.jpg. Noon, so the day survives any time zone."""
    for match in DATE_IN_NAME.finditer(name):
        try:
            return datetime(int(match[1]), int(match[2]), int(match[3]), 12)
        except ValueError:
            continue
    return None


def _process_item(db: Session, item: ImportItem, data: bytes) -> None:
    processed = process_upload(data)
    item.file_id = storage.save_variants(item.user_id, processed.variants)
    item.width, item.height = processed.width, processed.height
    item.exif_taken_at = processed.taken_at or date_from_name(item.original_name)
    detector = alignment_service.get_detector()
    result = None
    if detector is not None:
        full = Image.open(io.BytesIO(processed.variants["full"])).convert("RGB")
        with alignment_service.detect_lock:
            result = detector.detect(np.asarray(full))
    item.landmarks = result.to_json() if result else None
    item.status = ImportStatus.ready


def batch_items(db: Session, user: User, batch: str) -> list[ImportItem]:
    items = db.scalars(
        select(ImportItem)
        .where(ImportItem.user_id == user.id, ImportItem.batch == batch)
        .order_by(ImportItem.position)
    ).all()
    if not items:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Import not found")
    return list(items)


def discard(db: Session, user: User, batch: str) -> None:
    items = batch_items(db, user, batch)
    file_ids = [i.file_id for i in items if i.file_id]
    db.execute(delete(ImportItem).where(ImportItem.id.in_([i.id for i in items])))
    db.commit()
    for file_id in file_ids:
        storage.delete_variants(user.id, file_id)
    archive_path(user.id, batch).unlink(missing_ok=True)


def discard_stale(db: Session, user: User) -> None:
    """Forget imports left unsorted for a week."""
    cutoff = datetime.now(UTC).replace(tzinfo=None) - STALE_AFTER
    stale = db.scalars(
        select(ImportItem.batch)
        .where(ImportItem.user_id == user.id, ImportItem.created_at < cutoff)
        .distinct()
    ).all()
    for batch in stale:
        discard(db, user, batch)


@dataclass
class Assignment:
    item_id: int
    slot: Slot | None  # None: skip, the photo is dropped
    taken_on: date | None = None
    bonus_label: str | None = None


@dataclass
class CommitResult:
    created_entries: int = 0
    updated_entries: int = 0
    photos: int = 0
    skipped: int = 0
    conflicts: list[tuple[int, str, str]] = field(default_factory=list)  # id, name, reason


def commit(db: Session, user: User, batch: str, assignments: list[Assignment]) -> CommitResult:
    """Turn sorted photos into entries, grouped by date. A photo whose slot is already
    taken on that date stays in the import, reported as a conflict."""
    items = {i.id: i for i in batch_items(db, user, batch)}
    result = CommitResult()
    touched: set[tuple[Slot, str | None]] = set()
    dropped: list[ImportItem] = []
    placed: set[tuple[date, Slot]] = set()
    created: set[int] = set()
    updated: set[int] = set()

    for a in assignments:
        # pop: an id sent twice is handled once, so a photo can never be both placed and
        # dropped (its files deleted under it) or placed twice.
        item = items.pop(a.item_id, None)
        if item is None:
            continue
        if a.slot is None:
            dropped.append(item)
            continue
        if item.status != ImportStatus.ready or not item.file_id:
            result.conflicts.append((item.id, item.original_name, "not a usable photo"))
            continue
        day = a.taken_on or (item.exif_taken_at.date() if item.exif_taken_at else None)
        if day is None:
            result.conflicts.append((item.id, item.original_name, "no date"))
            continue
        if (day, a.slot) in placed:
            result.conflicts.append((item.id, item.original_name, "slot already used that day"))
            continue

        entry = db.scalar(
            select(Entry).where(Entry.user_id == user.id, Entry.taken_on == day).order_by(Entry.id)
        )
        if entry is None:
            entry = Entry(user_id=user.id, taken_on=day)
            db.add(entry)
            db.flush()
            created.add(entry.id)
        elif any(p.slot == a.slot for p in entry.photos):
            result.conflicts.append((item.id, item.original_name, "slot already used that day"))
            continue
        elif entry.id not in created:
            updated.add(entry.id)

        photo = Photo(
            slot=a.slot,
            bonus_label=clean_bonus_label(a.bonus_label) if a.slot == Slot.bonus else None,
            file_id=item.file_id,
            width=item.width,
            height=item.height,
            exif_taken_at=item.exif_taken_at,
            landmarks=item.landmarks,
            facing=facing(item.landmarks["points"])
            if a.slot == Slot.side and item.landmarks
            else None,
            # Detection already ran: no landmarks means it found nobody.
            align_status=AlignStatus.pending if item.landmarks else AlignStatus.poor,
            is_reference=False,
        )
        entry.photos.append(photo)
        placed.add((day, a.slot))
        db.delete(item)
        result.photos += 1
        touched.add(alignment_service.slot_key(photo))

    for item in dropped:
        db.delete(item)
    db.commit()
    for item in dropped:
        if item.file_id:
            storage.delete_variants(user.id, item.file_id)
    result.skipped = len(dropped)
    result.created_entries, result.updated_entries = len(created), len(updated)
    for slot, label in touched:
        alignment_service.realign_slot(db, user.id, slot, label)
    db.commit()
    return result
