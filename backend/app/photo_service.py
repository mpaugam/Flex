"""Photo lifecycle shared by the entry and photo routes: upload, replace, delete, serialise."""

from datetime import date

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app import storage
from app.config import get_settings
from app.imaging import InvalidImage, ProcessedImage, process_upload
from app.models import AlignStatus, Entry, Photo, Slot, User
from app.schemas import EntryOut, PhotoOut, PhotoUrls, clean_bonus_label

CHUNK = 1024 * 1024


def read_upload(upload: UploadFile) -> bytes:
    """Read an uploaded file, refusing anything larger than MAX_UPLOAD_MB."""
    limit = get_settings().max_upload_mb * 1024 * 1024
    chunks, size = [], 0
    while chunk := upload.file.read(CHUNK):
        size += len(chunk)
        if size > limit:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE,
                f"{upload.filename or 'File'} is larger than {get_settings().max_upload_mb} MB",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def process(upload: UploadFile, slot: Slot) -> ProcessedImage:
    try:
        return process_upload(read_upload(upload))
    except InvalidImage as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"{slot.value} photo: {exc}"
        ) from None


def get_owned_entry(db: Session, user: User, entry_id: int) -> Entry:
    entry = db.scalar(select(Entry).where(Entry.id == entry_id, Entry.user_id == user.id))
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entry not found")
    return entry


def get_owned_photo(db: Session, user: User, photo_id: int) -> Photo:
    photo = db.scalar(
        select(Photo).join(Entry).where(Photo.id == photo_id, Entry.user_id == user.id)
    )
    if photo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo not found")
    return photo


def _reset_alignment(photo: Photo) -> None:
    photo.landmarks = None
    photo.facing = None
    photo.flip = False
    photo.align_residual = None
    photo.align_status = AlignStatus.pending
    photo.adj_dx = photo.adj_dy = photo.adj_rot = 0.0
    photo.adj_scale = 1.0
    photo.adj_reference_id = None


def _fill(photo: Photo, image: ProcessedImage, file_id: str) -> None:
    photo.file_id = file_id
    photo.width = image.width
    photo.height = image.height
    photo.exif_taken_at = image.taken_at
    _reset_alignment(photo)


def default_taken_on(images: dict[Slot, ProcessedImage]) -> date:
    """EXIF date of the first photo (front, back, side, bonus order), else today."""
    for slot in Slot:
        image = images.get(slot)
        if image is not None and image.taken_at is not None:
            return image.taken_at.date()
    return date.today()


def store_new_photos(
    user: User, entry: Entry, images: dict[Slot, ProcessedImage], bonus_label: str | None
) -> list[str]:
    """Write files and attach new Photo rows to the entry. Returns the new file ids so the
    caller can delete them if the database commit fails."""
    file_ids: list[str] = []
    try:
        for slot, image in images.items():
            file_id = storage.save_variants(user.id, image.variants)
            file_ids.append(file_id)
            photo = Photo(slot=slot, is_reference=False)
            _fill(photo, image, file_id)
            photo.bonus_label = clean_bonus_label(bonus_label) if slot == Slot.bonus else None
            entry.photos.append(photo)
    except Exception:
        discard_files(user.id, file_ids)
        raise
    return file_ids


def replace_photo_file(
    db: Session, user: User, photo: Photo, image: ProcessedImage
) -> tuple[str, str]:
    """Point an existing photo at a new image. Returns (new_file_id, old_file_id).

    The swap is claimed with a conditional UPDATE on the old file id, so of two concurrent
    replaces of the same photo only one wins; the other gets a 409 and its files are
    deleted, instead of being left on disk with no row pointing to them."""
    old_file_id = photo.file_id
    new_file_id = storage.save_variants(user.id, image.variants)
    try:
        claimed = db.execute(
            update(Photo)
            .where(Photo.id == photo.id, Photo.file_id == old_file_id)
            .values(file_id=new_file_id)
            .execution_options(synchronize_session=False)
        ).rowcount
        if claimed != 1:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "This photo was changed meanwhile, try again"
            )
        _fill(photo, image, new_file_id)
        # Manual adjustments made against the old image of this reference no longer apply.
        db.execute(
            update(Photo).where(Photo.adj_reference_id == photo.id).values(adj_reference_id=None)
        )
    except Exception:
        db.rollback()
        discard_files(user.id, [new_file_id])
        raise
    return new_file_id, old_file_id


def discard_files(user_id: int, file_ids: list[str]) -> None:
    for file_id in file_ids:
        storage.delete_variants(user_id, file_id)


def commit_or_discard(db: Session, user_id: int, new_file_ids: list[str]) -> None:
    try:
        db.commit()
    except Exception:
        db.rollback()
        discard_files(user_id, new_file_ids)
        raise


def has_mask(photo: Photo) -> bool:
    return storage.variant_path(photo.entry.user_id, photo.file_id, "mask").exists()


def photo_out(photo: Photo) -> PhotoOut:
    # The file id in the URL changes with every upload, so the image can be cached forever.
    base = f"/api/photos/{photo.id}/img?v={photo.file_id}&size="
    return PhotoOut(
        id=photo.id,
        slot=photo.slot,
        bonus_label=photo.bonus_label,
        width=photo.width,
        height=photo.height,
        aspect=photo.width / photo.height,
        exif_taken_at=photo.exif_taken_at,
        align_status=photo.align_status,
        is_reference=photo.is_reference,
        urls=PhotoUrls(
            thumb=base + "thumb",
            display=base + "display",
            full=base + "full",
            mask=base + "mask" if has_mask(photo) else None,
        ),
    )


def entry_out(entry: Entry) -> EntryOut:
    order = list(Slot)
    return EntryOut(
        id=entry.id,
        taken_on=entry.taken_on,
        weight_kg=entry.weight_kg,
        body_fat_pct=entry.body_fat_pct,
        note=entry.note,
        waist_cm=entry.waist_cm,
        chest_cm=entry.chest_cm,
        arm_cm=entry.arm_cm,
        thigh_cm=entry.thigh_cm,
        phase=entry.phase,
        photos=[photo_out(p) for p in sorted(entry.photos, key=lambda p: order.index(p.slot))],
    )
