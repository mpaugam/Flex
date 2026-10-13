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
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app import storage
from app.alignment.align import align, body_height, canonical_points, needs_mirror
from app.alignment.anchors import JUMP_POINTS, MIN_SCORE, PRIOR, facing
from app.alignment.fit import CAMERA_STRETCH
from app.alignment.geometry import IDENTITY, Similarity, apply, compose
from app.alignment.transforms import centered_identity, manual, medoid_index, mirror
from app.colour import background_colour
from app.config import get_settings
from app.db import get_sessionmaker
from app.models import AlignStatus, Entry, Photo, Slot
from app.pose.base import PoseDetector, mirrored_name
from app.segmentation import get_segmenter, mask_jpeg

log = logging.getLogger(__name__)
# Side photos: one visible side, whichever it is, so compare every rigid point.
ANY_POINTS = tuple(PRIOR)
detect_lock = threading.Lock()  # one detection at a time: the model already uses all cores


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


def detect_photo(db: Session, photo: Photo, user_id: int) -> bool:
    """Detect the landmarks of a photo. Returns False, writing nothing, when the photo was
    replaced or deleted while the detector ran: its landmarks would belong to another image."""
    detector = get_detector()
    result = None
    if detector is not None:
        file_id = photo.file_id
        path = storage.variant_path(user_id, file_id, "full")
        image = np.asarray(Image.open(io.BytesIO(path.read_bytes())).convert("RGB"))
        with detect_lock:
            result = detector.detect(image)
        current = db.scalar(select(Photo.file_id).where(Photo.id == photo.id))
        if current != file_id:
            return False
    photo.landmarks = result.to_json() if result else None
    photo.colour_stats = None  # recomputed from the new landmarks, see ensure_colour_stats
    if photo.landmarks:
        write_mask(user_id, photo.file_id, photo.landmarks)
    is_side = photo.slot == Slot.side and photo.landmarks
    photo.facing = facing(photo.landmarks["points"]) if is_side else None
    if photo.landmarks is None:
        photo.align_status = AlignStatus.poor
        photo.align_residual = None
    return True


def write_mask(user_id: int, file_id: str, landmarks: dict | None) -> bool:
    """Compute and store the person mask of a photo (background blur). False when the model
    is missing or it failed: the blur then simply does not apply to that photo."""
    segmenter = get_segmenter()
    if segmenter is None:
        return False
    try:
        display = storage.variant_path(user_id, file_id, "display").read_bytes()
        with detect_lock:
            data = mask_jpeg(segmenter, display, landmarks)
        target = storage.variant_path(user_id, file_id, "mask")
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(target)
        # The photo may have been deleted or replaced while the model ran (it waits for the
        # detection lock): its files are gone, so the silhouette must not stay behind.
        if not storage.variant_path(user_id, file_id, "display").exists():
            target.unlink(missing_ok=True)
            return False
        return True
    except Exception:
        log.exception("Person mask failed for %s", file_id)
        return False


_masking: set[str] = set()


def masks_task(user_id: int, items: list[tuple[str, dict | None]]) -> None:
    """Background task: masks for photos that have none yet (from before the blur, imports)."""
    for file_id, landmarks in items:
        if file_id in _masking:
            continue
        _masking.add(file_id)
        try:
            if not storage.variant_path(user_id, file_id, "mask").exists():
                write_mask(user_id, file_id, landmarks)
        finally:
            _masking.discard(file_id)


COLOUR_BATCH = 40  # photos measured per timeline request at most (about 20 ms each)


def ensure_colour_stats(db: Session, user_id: int, photos: list[Photo]) -> None:
    """Measure the background colour of photos that have none yet (new, imported, or from
    before colour evening), a batch at a time so a long history spreads over a few loads."""
    missing = [
        p for p in photos if p.colour_stats is None and p.align_status != AlignStatus.pending
    ]
    for photo in missing[:COLOUR_BATCH]:
        path = storage.variant_path(user_id, photo.file_id, "display")
        try:
            photo.colour_stats = background_colour(path.read_bytes(), photo.landmarks) or []
        except OSError:
            continue
    if missing:
        db.commit()


def colour_target(db: Session, user_id: int) -> list[float] | None:
    """One background colour every photo is evened to, whatever its slot: the front
    reference's (else the first slot that has one). The four photos of a session then match
    each other as well as the history."""
    for slot in (Slot.front, Slot.back, Slot.side, Slot.bonus):
        reference = reference_of(slot_photos(db, user_id, slot, None))
        if reference is None:
            continue
        ensure_colour_stats(db, user_id, [reference])
        if reference.colour_stats:
            return reference.colour_stats
    return None


def detect_photos_task(photo_ids: list[int], user_id: int) -> None:
    """Background task: detect, then refresh the alignment status of the touched slots."""
    with get_sessionmaker()() as db:
        slots = set()
        for photo_id in photo_ids:
            photo = db.get(Photo, photo_id)
            if photo is None:
                continue  # deleted meanwhile
            try:
                if not detect_photo(db, photo, user_id):
                    db.rollback()
                    continue  # replaced or deleted meanwhile: its own task handles it
            except Exception:
                log.exception("Pose detection failed for photo %s", photo_id)
                photo.landmarks, photo.align_status = None, AlignStatus.poor
            try:
                db.commit()
            except StaleDataError:  # deleted between the check and the commit
                db.rollback()
                continue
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


CONSISTENCY_JUMP = 0.025  # fraction of body height, against both neighbours


def realign_slot(db: Session, user_id: int, slot: Slot, label: str | None) -> None:
    """Refit every photo of one slot timeline against its reference and refresh the cached
    results (matrix, status, residual, reason, stretch, consistency flags). About 10 ms per
    photo, so the whole slot is refreshed whenever anything in it changes."""
    photos = slot_photos(db, user_id, slot, label)
    reference = reference_of(photos)
    if reference is None:
        for photo in photos:
            _store_unaligned(photo, photo.width / photo.height)
        return
    ref_aspect = reference.width / reference.height
    for photo in photos:
        aspect = photo.width / photo.height
        if photo is reference:
            _store(photo, IDENTITY, AlignStatus.good, 0.0, None, 0.0, mirrored=False)
        elif photo.landmarks is None or reference.landmarks is None:
            _store_unaligned(photo, ref_aspect)
            if reference.landmarks is None and photo.landmarks is not None:
                photo.align_reason = "reference has no landmarks"
        else:
            mirrored = slot == Slot.side and needs_mirror(photo.landmarks, reference.landmarks)
            fit = align(
                photo.landmarks, aspect, reference.landmarks, ref_aspect, slot.value, mirrored
            )
            if fit.transform == Similarity():  # rejected fit: identity, centered
                matrix = centered_identity(aspect, ref_aspect)
            else:
                matrix = fit.transform.matrix
                if mirrored:
                    matrix = compose(matrix, mirror(aspect))
            residual = None if np.isnan(fit.rms) else fit.rms
            stretch = None if np.isnan(fit.stretch) else fit.stretch
            _store(
                photo,
                matrix,
                AlignStatus(fit.status),
                residual,
                fit.reason or None,
                stretch,
                mirrored,
            )
        if photo is not reference and photo.adj_reference_id == reference.id:
            photo.align_status = AlignStatus.manual
    _flag_consistency(photos, reference)


def _store(photo, matrix, status, residual, reason, stretch, mirrored) -> None:
    photo.align_matrix = [float(v) for v in np.asarray(matrix).reshape(-1)]
    photo.align_status = status
    photo.align_residual = residual
    photo.align_reason = reason
    photo.align_stretch = stretch
    photo.flip = mirrored


def _store_unaligned(photo: Photo, ref_aspect: float) -> None:
    pending = photo.landmarks is None and photo.align_status == AlignStatus.pending
    matrix = centered_identity(photo.width / photo.height, ref_aspect)
    status = AlignStatus.pending if pending else AlignStatus.poor
    reason = None if pending else "no landmarks"
    _store(photo, matrix, status, None, reason, None, mirrored=False)


def aligned_points(photo: Photo, names: tuple[str, ...]) -> dict[str, np.ndarray]:
    """Anchor positions of a photo in the reference frame, using the cached matrix."""
    if not photo.landmarks or not photo.align_matrix:
        return {}
    pts = canonical_points(photo.landmarks, photo.width / photo.height)
    matrix = np.array(photo.align_matrix).reshape(2, 3)
    # A mirrored side photo's left points land where the reference's right points are.
    rename = mirrored_name if photo.flip else (lambda n: n)
    return {
        rename(n): apply(matrix, np.array([pts[n][:2]]))[0]
        for n in pts
        if rename(n) in names and pts[n][2] >= MIN_SCORE
    }


def _flag_consistency(photos: list[Photo], reference: Photo) -> None:
    """Flags against neighbours: "camera" when the vertical stretch moved by more than the
    camera threshold since the previous photo, "jump" when the photo moves more than
    CONSISTENCY_JUMP against both neighbours once aligned."""
    ref_points = canonical_points(reference.landmarks, 1.0) if reference.landmarks else {}
    height = body_height(ref_points) if ref_points else None
    aligned = [p for p in photos if p.landmarks and p.align_matrix]
    names = JUMP_POINTS if aligned and aligned[0].slot != Slot.side else ANY_POINTS
    points = {p.id: aligned_points(p, names) for p in aligned}

    def jump(a: Photo, b: Photo) -> float | None:
        pa, pb = points[a.id], points[b.id]
        common = [n for n in pa if n in pb]
        if not common or not height:
            return None
        d = np.array([np.linalg.norm(pa[n] - pb[n]) for n in common]) / height
        return float(np.sqrt(np.mean(d**2)))

    for photo in photos:
        photo.align_flags = None
    for i, photo in enumerate(aligned):
        flags = []
        prev = aligned[i - 1] if i > 0 else None
        nxt = aligned[i + 1] if i + 1 < len(aligned) else None
        stretches = (photo.align_stretch, prev.align_stretch if prev else None)
        if None not in stretches and abs(stretches[0] - stretches[1]) > CAMERA_STRETCH:
            flags.append("camera")
        if prev and nxt:
            j1, j2 = jump(prev, photo), jump(photo, nxt)
            if j1 is not None and j2 is not None and min(j1, j2) > CONSISTENCY_JUMP:
                flags.append("jump")
        photo.align_flags = flags or None


def final_matrix(photo: Photo, reference: Photo | None) -> np.ndarray:
    """The matrix the viewer renders: cached fit, then the manual adjustment if it was made
    against the current reference."""
    ref_aspect = (reference or photo).width / (reference or photo).height
    if photo.align_matrix:
        matrix = np.array(photo.align_matrix).reshape(2, 3)
    else:
        matrix = centered_identity(photo.width / photo.height, ref_aspect)
    if reference is not None and photo is not reference and photo.adj_reference_id == reference.id:
        adj = manual(photo.adj_dx, photo.adj_dy, photo.adj_scale, photo.adj_rot, ref_aspect)
        matrix = compose(adj, matrix)
    return matrix


def suggested_reference(photos: list[Photo]) -> Photo | None:
    """The medoid: the photo closest to all the others once aligned."""
    aligned = [p for p in photos if p.landmarks and p.align_matrix]
    if len(aligned) < 3:
        return None
    names = JUMP_POINTS if aligned[0].slot != Slot.side else ANY_POINTS
    index = medoid_index([aligned_points(p, names) for p in aligned], names)
    return None if index is None else aligned[index]


GUIDE_POINTS = {
    "head": ("head",),
    "shoulders": ("left_shoulder", "right_shoulder"),
    "hips": ("left_hip", "right_hip"),
    "knees": ("left_knee", "right_knee"),
    "feet": ("left_heel", "right_heel", "left_ankle", "right_ankle"),
}


def guides(reference: Photo | None) -> dict[str, float]:
    """Heights (canonical y, reference frame) of the horizontal guide lines, from the
    reference's landmarks. They are the same for the whole timeline."""
    if reference is None or not reference.landmarks:
        return {}
    pts = canonical_points(reference.landmarks, reference.width / reference.height)
    out = {}
    for name, keys in GUIDE_POINTS.items():
        if name == "feet":  # heels if visible, else ankles
            keys = [k for k in keys[:2] if k in pts and pts[k][2] >= MIN_SCORE] or keys[2:]
        ys = [pts[k][1] for k in keys if k in pts and pts[k][2] >= MIN_SCORE]
        if ys:
            out[name] = float(np.mean(ys))
    return out


# Every timeline is shown in a frame of this aspect (width / height), so the four panels of
# the viewer have the same size whatever the photos' own aspect.
FRAME_ASPECT = 0.6
HEAD_POINTS = ("head", "nose", "left_eye", "right_eye", "left_ear", "right_ear")
FEET_POINTS = (
    "left_heel",
    "right_heel",
    "left_ankle",
    "right_ankle",
    "left_big_toe",
    "right_big_toe",
)
CENTER_POINTS = (
    "left_shoulder",
    "right_shoulder",
    "left_hip",
    "right_hip",
    "left_ankle",
    "right_ankle",
)


def display_frame(reference: Photo | None) -> tuple[float, float, float, float]:
    """(x, y, width, height) in the reference's canonical frame: the body of the reference
    from just above the head to just below the feet, centred, at FRAME_ASPECT. Parts of it
    that no photo covers are shown on the neutral stage colour."""
    if reference is None:
        return (0.0, 0.0, FRAME_ASPECT, 1.0)
    ref_aspect = reference.width / reference.height
    # Fallback: the largest FRAME_ASPECT box centred in the reference photo.
    if ref_aspect >= FRAME_ASPECT:
        fallback = ((ref_aspect - FRAME_ASPECT) / 2, 0.0, FRAME_ASPECT, 1.0)
    else:
        h = ref_aspect / FRAME_ASPECT
        fallback = (0.0, (1 - h) / 2, ref_aspect, h)
    if not reference.landmarks:
        return fallback
    pts = canonical_points(reference.landmarks, ref_aspect)

    def visible(names):
        return [pts[n] for n in names if n in pts and pts[n][2] >= MIN_SCORE]

    head, feet, center = visible(HEAD_POINTS), visible(FEET_POINTS), visible(CENTER_POINTS)
    if not head or not feet or not center:
        return fallback
    top_y = min(p[1] for p in head)
    bottom_y = max(p[1] for p in feet)
    body = bottom_y - top_y
    if body <= 0:
        return fallback
    top = top_y - 0.12 * body
    height = (bottom_y + 0.06 * body) - top
    width = FRAME_ASPECT * height
    cx = float(np.mean([p[0] for p in center]))
    return (cx - width / 2, top, width, height)


# Bump when the fit or the status rules change: on start, every slot of every user is then
# refitted once, so cached statuses and matrices follow the new rules.
ALIGNMENT_RULES = 2  # 2: thresholds 2% / 4% and display frames (0.4.0)
RULES_KEY = "alignment_rules"


COLOUR_KEY = "colour_rules"


def refresh_if_rules_changed() -> None:
    from app.app_settings import get_value, set_value
    from app.colour import COLOUR_RULES

    with get_sessionmaker()() as db:
        # A new background measure: forget the stored stats, they are measured again on the
        # next timeline loads (about 20 ms per photo).
        if get_value(db, COLOUR_KEY, None) != COLOUR_RULES:
            db.execute(update(Photo).values(colour_stats=None))
            set_value(db, COLOUR_KEY, COLOUR_RULES)
            db.commit()
        if get_value(db, RULES_KEY, None) == ALIGNMENT_RULES:
            return
        keys = db.execute(
            select(Entry.user_id, Photo.slot, func.lower(Photo.bonus_label))
            .join(Photo, Photo.entry_id == Entry.id)
            .distinct()
        ).all()
        for user_id, slot, label in keys:
            realign_slot(db, user_id, slot, label if slot == Slot.bonus else None)
            db.commit()
        set_value(db, RULES_KEY, ALIGNMENT_RULES)
        db.commit()
        log.info("Alignment rules %s: %d timelines refitted", ALIGNMENT_RULES, len(keys))
