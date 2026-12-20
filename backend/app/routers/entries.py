from datetime import date

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.alignment_service import detect_photos_task, realign_slot, slot_key
from app.db import get_db
from app.deps import by_access_token, get_current_user, measurements_writer, read_user
from app.imaging import ProcessedImage
from app.models import Entry, Photo, Slot, User, WeightUnit
from app.photo_service import (
    commit_or_discard,
    default_taken_on,
    discard_files,
    entry_out,
    get_owned_entry,
    photo_out,
    process,
    replace_photo_file,
    store_new_photos,
)
from app.schemas import (
    MEASUREMENTS,
    NOTE_MAX,
    EntryOut,
    EntryUpdate,
    PhotoOut,
    clean_bonus_label,
    to_kg,
)

router = APIRouter(prefix="/api/entries", tags=["entries"])


@router.get("", response_model=list[EntryOut])
def list_entries(
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    user: User = Depends(read_user),
    db: Session = Depends(get_db),
):
    """Every entry, oldest first; from and to (inclusive, YYYY-MM-DD) narrow the range."""
    return [entry_out(e) for e in entries_between(db, user, from_, to)]


def entries_between(db: Session, user: User, start: date | None, end: date | None) -> list[Entry]:
    query = select(Entry).where(Entry.user_id == user.id)
    if start is not None:
        query = query.where(Entry.taken_on >= start)
    if end is not None:
        query = query.where(Entry.taken_on <= end)
    return list(
        db.scalars(query.options(selectinload(Entry.photos)).order_by(Entry.taken_on, Entry.id))
    )


@router.get("/{entry_id}", response_model=EntryOut)
def get_entry(entry_id: int, user: User = Depends(read_user), db: Session = Depends(get_db)):
    return entry_out(get_owned_entry(db, user, entry_id))


@router.post("", response_model=EntryOut, status_code=status.HTTP_201_CREATED)
def create_entry(
    taken_on: date | None = Form(None),
    weight: float | None = Form(None, gt=0, lt=1500),
    unit: WeightUnit | None = Form(None),
    body_fat: float | None = Form(None, ge=1, le=75),
    note: str | None = Form(None, max_length=NOTE_MAX),
    bonus_label: str | None = Form(None),
    front: UploadFile | None = File(None),
    back: UploadFile | None = File(None),
    side: UploadFile | None = File(None),
    bonus: UploadFile | None = File(None),
    background: BackgroundTasks = None,
    request: Request = None,
    user: User = Depends(measurements_writer),
    db: Session = Depends(get_db),
):
    uploads = {Slot.front: front, Slot.back: back, Slot.side: side, Slot.bonus: bonus}
    if by_access_token(request) and any(u is not None for u in uploads.values()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Access tokens cannot upload photos")
    # Decode and validate every photo before writing anything.
    images: dict[Slot, ProcessedImage] = {
        slot: process(upload, slot) for slot, upload in uploads.items() if upload is not None
    }
    entry = Entry(
        user_id=user.id,
        taken_on=taken_on or default_taken_on(images),
        weight_kg=to_kg(weight, unit or user.weight_unit),
        body_fat_pct=body_fat,
        note=(note or "").strip() or None,
    )
    db.add(entry)
    new_file_ids = store_new_photos(user, entry, images, bonus_label)
    commit_or_discard(db, user.id, new_file_ids)
    if entry.photos:
        background.add_task(detect_photos_task, [p.id for p in entry.photos], user.id)
    return entry_out(entry)


@router.patch("/{entry_id}", response_model=EntryOut)
def update_entry(
    entry_id: int,
    body: EntryUpdate,
    request: Request,
    user: User = Depends(measurements_writer),
    db: Session = Depends(get_db),
):
    entry = get_owned_entry(db, user, entry_id)
    fields = body.model_fields_set
    if "taken_on" in fields and by_access_token(request):
        # The date orders the timelines and picks the reference: not a measurement.
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Access tokens cannot change the date")
    if "taken_on" in fields:
        if body.taken_on is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "taken_on cannot be empty")
        entry.taken_on = body.taken_on
    if "weight" in fields:
        entry.weight_kg = to_kg(body.weight, body.unit or user.weight_unit)
    if "body_fat_pct" in fields:
        entry.body_fat_pct = body.body_fat_pct
    if "note" in fields:
        entry.note = (body.note or "").strip() or None
    for name in MEASUREMENTS:
        if name in fields:
            setattr(entry, name, getattr(body, name))
    if "phase" in fields:
        entry.phase = body.phase
    if "conditions" in fields:
        entry.conditions = body.conditions
    db.commit()
    if "taken_on" in fields:
        # The order changed, so the default reference (the earliest photo) may have too.
        realign_slots(db, user, {slot_key(p) for p in entry.photos})
    return entry_out(entry)


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_entry(
    entry_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    entry = get_owned_entry(db, user, entry_id)
    file_ids = [p.file_id for p in entry.photos]
    slots = {slot_key(p) for p in entry.photos}
    db.delete(entry)
    db.commit()
    discard_files(user.id, file_ids)
    realign_slots(db, user, slots)


@router.put("/{entry_id}/photos/{slot}", response_model=PhotoOut)
def put_photo(
    entry_id: int,
    slot: Slot,
    file: UploadFile = File(...),
    bonus_label: str | None = Form(None),
    background: BackgroundTasks = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Add the photo of a slot, or replace it (a new file id, alignment starts over)."""
    entry = get_owned_entry(db, user, entry_id)
    image = process(file, slot)
    existing = db.scalar(select(Photo).where(Photo.entry_id == entry.id, Photo.slot == slot))
    if existing is None:
        new_file_ids = store_new_photos(user, entry, {slot: image}, bonus_label)
        commit_or_discard(db, user.id, new_file_ids)
        photo = next(p for p in entry.photos if p.slot == slot)
        background.add_task(detect_photos_task, [photo.id], user.id)
        return photo_out(photo)

    old_key = slot_key(existing)
    new_file_id, old_file_id = replace_photo_file(db, user, existing, image)
    if slot == Slot.bonus and bonus_label is not None:
        existing.bonus_label = clean_bonus_label(bonus_label)
    commit_or_discard(db, user.id, [new_file_id])
    discard_files(user.id, [old_file_id])
    if slot_key(existing) != old_key:
        realign_slots(db, user, {old_key})  # it left its old bonus timeline
    background.add_task(detect_photos_task, [existing.id], user.id)
    return photo_out(existing)


def realign_slots(db: Session, user: User, slots) -> None:
    for slot, label in slots:
        realign_slot(db, user.id, slot, label)
    db.commit()
