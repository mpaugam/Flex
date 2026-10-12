"""Pose detection on upload and per-slot alignment status, against the database.

Detection runs after the upload response (FastAPI background task). Pose detection is
optional at runtime: without the model files the photos are marked poor and can still be
adjusted by hand.
"""

import io
import logging
import threading
from functools import lru_cache

import numpy as np
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import storage
from app.alignment.align import align, needs_mirror
from app.alignment.anchors import facing
from app.config import get_settings
from app.db import get_sessionmaker
from app.models import AlignStatus, Entry, Photo, Slot
from app.pose.base import PoseDetector

log = logging.getLogger(__name__)
_detect_lock = threading.Lock()  # one detection at a time: the model already uses all cores


@lru_cache
def get_detector() -> PoseDetector | None:
    from app.pose.rtmpose import POSE_MODEL, RTMPoseDetector

    models_dir = get_settings().models_dir
    if not (models_dir / POSE_MODEL).exists():
        log.warning("Pose model not found in %s: automatic alignment is disabled", models_dir)
        return None
    try:
        return RTMPoseDetector(models_dir)
    except Exception:
        log.exception("Could not load the pose model: automatic alignment is disabled")
        return None


def detect_photo(db: Session, photo: Photo, user_id: int) -> None:
    detector = get_detector()
    result = None
    if detector is not None:
        path = storage.variant_path(user_id, photo.file_id, "full")
        image = np.asarray(Image.open(io.BytesIO(path.read_bytes())).convert("RGB"))
        with _detect_lock:
            result = detector.detect(image)
    photo.landmarks = result.to_json() if result else None
    is_side = photo.slot == Slot.side and photo.landmarks
    photo.facing = facing(photo.landmarks["points"]) if is_side else None
    if photo.landmarks is None:
        photo.align_status = AlignStatus.poor
        photo.align_residual = None


def detect_photos_task(photo_ids: list[int], user_id: int) -> None:
    """Background task: detect, then refresh the alignment status of the touched slots."""
    with get_sessionmaker()() as db:
        slots = set()
        for photo_id in photo_ids:
            photo = db.get(Photo, photo_id)
            if photo is None:
                continue  # deleted meanwhile
            file_id = photo.file_id
            try:
                detect_photo(db, photo, user_id)
            except Exception:
                log.exception("Pose detection failed for photo %s", photo_id)
                photo.landmarks, photo.align_status = None, AlignStatus.poor
            db.commit()
            db.refresh(photo)
            if photo.file_id != file_id:
                continue  # replaced meanwhile: its own task will handle it
            slots.add(slot_key(photo))
        for slot, label in slots:
            realign_slot(db, user_id, slot, label)
        db.commit()


def slot_key(photo: Photo) -> tuple[Slot, str | None]:
    label = photo.bonus_label.lower() if photo.slot == Slot.bonus and photo.bonus_label else None
    return photo.slot, label


def slot_photos(db: Session, user_id: int, slot: Slot, label: str | None) -> list[Photo]:
    query = (
        select(Photo)
        .join(Entry)
        .where(Entry.user_id == user_id, Photo.slot == slot)
        .order_by(Entry.taken_on, Entry.id)
    )
    if slot == Slot.bonus:
        if label is None:
            query = query.where(Photo.bonus_label.is_(None))
        else:
            query = query.where(func.lower(Photo.bonus_label) == label)
    return list(db.scalars(query))


def reference_of(photos: list[Photo]) -> Photo | None:
    """The user-chosen reference, else the earliest photo with landmarks."""
    chosen = next((p for p in photos if p.is_reference), None)
    return chosen or next((p for p in photos if p.landmarks), None)


def realign_slot(db: Session, user_id: int, slot: Slot, label: str | None) -> None:
    """Recompute align_status and align_residual of every photo of one slot timeline.
    Fits are a few milliseconds each, so the whole slot is refreshed at once."""
    photos = slot_photos(db, user_id, slot, label)
    reference = reference_of(photos)
    for photo in photos:
        if photo.landmarks is None:
            if photo.align_status != AlignStatus.pending:
                photo.align_status, photo.align_residual = AlignStatus.poor, None
            continue
        if photo is reference:
            photo.align_status, photo.align_residual = AlignStatus.good, 0.0
            continue
        mirror = slot == Slot.side and needs_mirror(photo.landmarks, reference.landmarks)
        fit = align(
            photo.landmarks,
            photo.width / photo.height,
            reference.landmarks,
            reference.width / reference.height,
            slot.value,
            mirror,
        )
        photo.align_residual = None if np.isnan(fit.rms) else fit.rms
        if photo.adj_reference_id == reference.id:
            photo.align_status = AlignStatus.manual
        else:
            photo.align_status = AlignStatus(fit.status)
