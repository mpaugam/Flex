from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app import storage
from app.alignment_service import realign_slot, slot_key
from app.db import get_db
from app.deps import get_current_user, read_user
from app.imaging import InvalidImage, taken_at_from_bytes
from app.models import User
from app.photo_service import discard_files, get_owned_photo, read_upload
from app.schemas import ExifOut

router = APIRouter(prefix="/api", tags=["photos"])

IMMUTABLE = "private, max-age=31536000, immutable"


@router.get("/photos/{photo_id}/img")
def photo_image(
    photo_id: int,
    size: Literal["thumb", "display", "full", "mask"] = "display",
    user: User = Depends(read_user),
    db: Session = Depends(get_db),
):
    photo = get_owned_photo(db, user, photo_id)
    path = storage.variant_path(user.id, photo.file_id, size)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Image file is missing")
    return FileResponse(
        path,
        media_type="image/jpeg",
        headers={"Cache-Control": IMMUTABLE, "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_photo(
    photo_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    photo = get_owned_photo(db, user, photo_id)
    file_id, (slot, label) = photo.file_id, slot_key(photo)
    db.delete(photo)
    db.commit()
    discard_files(user.id, [file_id])
    realign_slot(db, user.id, slot, label)
    db.commit()


@router.post("/exif", response_model=ExifOut)
def exif_date(file: UploadFile = File(...), _: User = Depends(get_current_user)):
    """Capture date of a photo, so the add-entry form can prefill its date. Nothing is stored."""
    try:
        taken_at = taken_at_from_bytes(read_upload(file))
    except InvalidImage as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return ExifOut(taken_at=taken_at, taken_on=taken_at.date() if taken_at else None)
