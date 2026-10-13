import numpy as np
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.alignment.framing import framing_hints
from app.alignment.geometry import svg_matrix
from app.alignment.transforms import is_identity_adjustment
from app.alignment_service import (
    colour_target,
    detect_photos_task,
    display_frame,
    ensure_colour_stats,
    final_matrix,
    guides,
    masks_task,
    realign_slot,
    reference_of,
    slot_key,
    slot_photos,
    suggested_reference,
)
from app.colour import gains
from app.db import get_db
from app.deps import get_current_user
from app.models import AlignStatus, Entry, Photo, Slot, User
from app.photo_service import get_owned_photo, has_mask, photo_out
from app.pose.base import HALPE26
from app.schemas import (
    AdjustIn,
    FramingHint,
    LandmarksIn,
    PhotoAlignment,
    PhotoReference,
    ReviewItem,
    TimelineItem,
    TimelineOut,
    TimelineSlot,
    clean_bonus_label,
)
from app.segmentation import get_segmenter

router = APIRouter(prefix="/api", tags=["alignment"])

MASK_BATCH = 30  # masks computed after one timeline request at most (about 0.5 s each)


def _label_key(slot: Slot, label: str | None) -> str | None:
    cleaned = clean_bonus_label(label) if slot == Slot.bonus else None
    return cleaned.lower() if cleaned else None


def _refresh(db: Session, user: User, photo: Photo) -> None:
    slot, label = slot_key(photo)
    realign_slot(db, user.id, slot, label)
    db.commit()


@router.get("/timeline/slots", response_model=list[TimelineSlot])
def timeline_slots(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The timelines that exist: one per slot, and one per bonus label."""
    label = func.lower(Photo.bonus_label)
    rows = db.execute(
        select(Photo.slot, label, func.min(Photo.bonus_label), func.count())
        .join(Entry)
        .where(Entry.user_id == user.id)
        .group_by(Photo.slot, label)
    ).all()
    order = list(Slot)
    out = [
        TimelineSlot(slot=slot, label=display if slot == Slot.bonus else None, count=count)
        for slot, _, display, count in rows
    ]
    return sorted(out, key=lambda s: (order.index(s.slot), (s.label or "").lower()))


@router.get("/timeline", response_model=TimelineOut)
def timeline(
    slot: Slot,
    background: BackgroundTasks,
    label: str | None = Query(None, max_length=64),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    key = _label_key(slot, label)
    photos = slot_photos(db, user.id, slot, key)
    stale = any(p.align_matrix is None and p.align_status != AlignStatus.pending for p in photos)
    if stale:  # cache not built yet (for example right after a migration)
        realign_slot(db, user.id, slot, key)
        db.commit()
    reference = reference_of(photos)
    ensure_colour_stats(db, user.id, photos)
    target = colour_target(db, user.id)
    # Person masks for the background blur, for photos from before it (or imported).
    unmasked = [(p.file_id, p.landmarks) for p in photos if p.landmarks and not has_mask(p)][
        :MASK_BATCH
    ]
    if unmasked and get_segmenter() is not None:
        background.add_task(masks_task, user.id, unmasked)
    suggested = suggested_reference(photos)
    items = []
    for photo in photos:
        entry = photo.entry
        adjust = None
        if reference is not None and photo.adj_reference_id == reference.id:
            adjust = AdjustIn(
                dx=photo.adj_dx, dy=photo.adj_dy, scale=photo.adj_scale, rot=photo.adj_rot
            )
        items.append(
            TimelineItem(
                entry_id=entry.id,
                photo_id=photo.id,
                taken_on=entry.taken_on,
                weight_kg=entry.weight_kg,
                body_fat_pct=entry.body_fat_pct,
                aspect=photo.width / photo.height,
                matrix=svg_matrix(final_matrix(photo, reference)),
                align_status=photo.align_status,
                align_residual=photo.align_residual,
                align_reason=photo.align_reason,
                flags=photo.align_flags or [],
                mirrored=photo.flip,
                is_reference=photo is reference,
                adjust=adjust,
                framing=_framing(photo, reference),
                colour_gain=gains(photo.colour_stats, target),
                urls=photo_out(photo).urls,
            )
        )
    return TimelineOut(
        slot=slot,
        label=photos[0].bonus_label if photos and slot == Slot.bonus else None,
        ref_aspect=reference.width / reference.height if reference else 1.0,
        reference_id=reference.id if reference else None,
        reference_is_chosen=bool(reference and reference.is_reference),
        suggested_reference_id=suggested.id if suggested else None,
        guides=guides(reference),
        frame=list(display_frame(reference)),
        items=items,
    )


def _framing(photo: Photo, reference: Photo | None) -> list[FramingHint]:
    if reference is None or photo is reference:
        return []
    hints = framing_hints(
        photo.landmarks,
        photo.width / photo.height,
        photo.align_matrix,
        reference.landmarks,
        reference.width / reference.height,
        photo.align_stretch,
        mirrored=photo.flip,
    )
    return [FramingHint(code=h.code, value=h.value) for h in hints]


def _adjust_of(photo: Photo, reference: Photo | None) -> AdjustIn | None:
    if reference is None or photo.adj_reference_id != reference.id:
        return None
    return AdjustIn(dx=photo.adj_dx, dy=photo.adj_dy, scale=photo.adj_scale, rot=photo.adj_rot)


@router.get("/photos/{photo_id}/alignment", response_model=PhotoAlignment)
def photo_alignment(
    photo_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    photo = get_owned_photo(db, user, photo_id)
    slot, label = slot_key(photo)
    photos = slot_photos(db, user.id, slot, label)
    reference = reference_of(photos)
    index = next(i for i, p in enumerate(photos) if p.id == photo.id)
    previous = photos[index - 1] if index > 0 else None
    landmarks = None
    if photo.landmarks:
        landmarks = {n: v[:3] for n, v in photo.landmarks["points"].items() if n in HALPE26}
    auto = (
        np.array(photo.align_matrix).reshape(2, 3)
        if photo.align_matrix
        else final_matrix(photo, None)
    )
    return PhotoAlignment(
        photo_id=photo.id,
        entry_id=photo.entry_id,
        taken_on=photo.entry.taken_on,
        slot=photo.slot,
        label=photo.bonus_label if photo.slot == Slot.bonus else None,
        aspect=photo.width / photo.height,
        urls=photo_out(photo).urls,
        landmarks=landmarks,
        edited=(photo.landmarks or {}).get("edited", []),
        auto_matrix=svg_matrix(auto),
        adjust=_adjust_of(photo, reference),
        previous_adjust=_adjust_of(previous, reference) if previous else None,
        align_status=photo.align_status,
        align_residual=photo.align_residual,
        align_reason=photo.align_reason,
        flags=photo.align_flags or [],
        is_reference=photo is reference,
        reference=PhotoReference(
            photo_id=reference.id,
            taken_on=reference.entry.taken_on,
            aspect=reference.width / reference.height,
            urls=photo_out(reference).urls,
        )
        if reference
        else None,
        guides=guides(reference),
    )


@router.post("/photos/{photo_id}/reference", status_code=status.HTTP_204_NO_CONTENT)
def set_reference(
    photo_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Make this photo the reference of its timeline (one per slot, and per bonus label)."""
    photo = get_owned_photo(db, user, photo_id)
    slot, label = slot_key(photo)
    for other in slot_photos(db, user.id, slot, label):
        other.is_reference = other.id == photo.id
    _refresh(db, user, photo)


@router.delete("/photos/{photo_id}/reference", status_code=status.HTTP_204_NO_CONTENT)
def unset_reference(
    photo_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Back to the default reference (the earliest photo)."""
    photo = get_owned_photo(db, user, photo_id)
    photo.is_reference = False
    _refresh(db, user, photo)


@router.patch("/photos/{photo_id}/adjust", status_code=status.HTTP_204_NO_CONTENT)
def adjust_photo(
    photo_id: int,
    body: AdjustIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    photo = get_owned_photo(db, user, photo_id)
    slot, label = slot_key(photo)
    reference = reference_of(slot_photos(db, user.id, slot, label))
    if reference is None or reference.id == photo.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The reference photo cannot be adjusted")
    photo.adj_dx, photo.adj_dy, photo.adj_scale, photo.adj_rot = (
        body.dx,
        body.dy,
        body.scale,
        body.rot,
    )
    identity = is_identity_adjustment(body.dx, body.dy, body.scale, body.rot)
    photo.adj_reference_id = None if identity else reference.id
    _refresh(db, user, photo)


@router.delete("/photos/{photo_id}/adjust", status_code=status.HTTP_204_NO_CONTENT)
def reset_adjustment(
    photo_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    photo = get_owned_photo(db, user, photo_id)
    photo.adj_dx = photo.adj_dy = photo.adj_rot = 0.0
    photo.adj_scale = 1.0
    photo.adj_reference_id = None
    _refresh(db, user, photo)


@router.put("/photos/{photo_id}/landmarks", status_code=status.HTTP_204_NO_CONTENT)
def correct_landmarks(
    photo_id: int,
    body: LandmarksIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """User-corrected joints. The alignment is refitted from them, which is better than
    nudging the transform by hand."""
    photo = get_owned_photo(db, user, photo_id)
    if photo.landmarks is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This photo has no detected landmarks")
    unknown = set(body.points) - set(HALPE26)
    if unknown:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown landmarks: {sorted(unknown)}"
        )
    for name, (x, y) in body.points.items():
        if not (0 <= x <= 1 and 0 <= y <= 1):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, f"{name} is outside the photo"
            )
    landmarks = {**photo.landmarks, "points": dict(photo.landmarks["points"])}
    edited = set(landmarks.get("edited", []))
    for name, (x, y) in body.points.items():
        # A point placed by hand is trusted fully and has no detector spread.
        landmarks["points"][name] = [x, y, 1.0, 0.0]
        edited.add(name)
    landmarks["edited"] = sorted(edited)
    photo.landmarks = landmarks  # new object, so SQLAlchemy sees the JSON change
    _refresh(db, user, photo)


@router.post("/photos/{photo_id}/realign", status_code=status.HTTP_202_ACCEPTED)
def realign_photo(
    photo_id: int,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Run the automatic detection again, dropping corrected joints."""
    photo = get_owned_photo(db, user, photo_id)
    photo.landmarks = None
    photo.align_status = AlignStatus.pending
    db.commit()
    background.add_task(detect_photos_task, [photo.id], user.id)
    return {"status": "pending"}


@router.get("/alignment/review", response_model=list[ReviewItem])
def review_queue(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Photos that need a look: status review or poor only. Consistency flags (camera
    change, jump) are shown as hints on those photos, not queued on their own."""
    photos = db.scalars(
        select(Photo)
        .join(Entry)
        .where(Entry.user_id == user.id)
        .order_by(Entry.taken_on.desc(), Entry.id.desc())
    ).all()
    order = list(Slot)
    items = [
        ReviewItem(
            photo_id=p.id,
            entry_id=p.entry_id,
            taken_on=p.entry.taken_on,
            slot=p.slot,
            label=p.bonus_label if p.slot == Slot.bonus else None,
            align_status=p.align_status,
            align_residual=p.align_residual,
            align_reason=p.align_reason,
            flags=p.align_flags or [],
            thumb=photo_out(p).urls.thumb,
        )
        for p in photos
        if p.align_status in (AlignStatus.review, AlignStatus.poor)
    ]
    return sorted(items, key=lambda i: (-i.taken_on.toordinal(), order.index(i.slot)))
