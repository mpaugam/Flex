"""Personal export: every photo (full size), a CSV of the entries and the backup manifest
(app.restore), as one ZIP; and the image and video exports."""

import csv
import io
import os
import re
import tempfile
import zipfile
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from starlette.background import BackgroundTask

from app import exports, restore, storage
from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user, read_user
from app.models import Entry, Slot, User
from app.photo_service import get_owned_photo
from app.render import Look
from app.schemas import LB_PER_KG, MEASUREMENTS

router = APIRouter(prefix="/api", tags=["export"])


def _safe(label: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", label).strip("-").lower()[:40] or "extra"


def photo_name(day: date, slot: Slot, label: str | None) -> str:
    name = "extra" if slot == Slot.bonus else slot.value
    if slot == Slot.bonus and label:
        name = f"extra-{_safe(label)}"
    return f"{day.isoformat()}_{name}.jpg"


@router.get("/export")
def export_zip(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    entries = db.scalars(
        select(Entry)
        .where(Entry.user_id == user.id)
        .options(selectinload(Entry.photos))
        .order_by(Entry.taken_on, Entry.id)
    ).all()

    rows = io.StringIO()
    writer = csv.writer(rows)
    writer.writerow(
        [
            "date",
            "weight_kg",
            "weight_lb",
            "body_fat_pct",
            *MEASUREMENTS,
            "conditions",
            "phase",
            "note",
            "photos",
        ]
    )
    tmp_dir = get_settings().data_dir / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=tmp_dir, suffix=".zip", delete=False)  # noqa: SIM115
    used: set[str] = set()
    photo_files: dict[int, str] = {}
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as archive:
        for entry in entries:
            names = []
            for photo in entry.photos:
                name = photo_name(entry.taken_on, photo.slot, photo.bonus_label)
                stem, n = name[:-4], 2
                while name in used:  # two entries on the same day
                    name, n = f"{stem}-{n}.jpg", n + 1
                used.add(name)
                path = storage.variant_path(user.id, photo.file_id, "full")
                if path.is_file():
                    archive.write(path, f"photos/{name}")
                    names.append(name)
                    photo_files[photo.id] = f"photos/{name}"
            kg = entry.weight_kg
            writer.writerow(
                [
                    entry.taken_on.isoformat(),
                    f"{kg:.2f}" if kg is not None else "",
                    f"{kg * LB_PER_KG:.2f}" if kg is not None else "",
                    f"{entry.body_fat_pct:.1f}" if entry.body_fat_pct is not None else "",
                    *(
                        f"{value:.1f}" if (value := getattr(entry, name)) is not None else ""
                        for name in MEASUREMENTS
                    ),
                    entry.conditions or "",
                    entry.phase or "",
                    entry.note or "",
                    " ".join(names),
                ]
            )
        archive.writestr("entries.csv", rows.getvalue())
        # After the photos: an adjustment refers to its reference, maybe in a later entry.
        manifest = [restore.entry_record(e, photo_files) for e in entries]
        archive.writestr(restore.MANIFEST, restore.manifest(user, manifest), zipfile.ZIP_DEFLATED)
    tmp.close()

    filename = f"flex-export-{date.today().isoformat()}.zip"
    return FileResponse(
        tmp.name,
        media_type="application/zip",
        filename=filename,
        headers={"Cache-Control": "no-store"},
        background=BackgroundTask(os.unlink, tmp.name),
    )


@router.get("/export/compare.png")
def compare_image(
    a: int,
    b: int,
    blur_face: bool = False,
    blur_background: bool = False,
    even_colours: bool = False,
    user: User = Depends(read_user),
    db: Session = Depends(get_db),
):
    """Side by side before/after, both photos aligned, date and weight under each."""
    photo_a, photo_b = get_owned_photo(db, user, a), get_owned_photo(db, user, b)
    png = exports.compare_png(
        db, user, photo_a, photo_b, Look(blur_face, blur_background, even_colours)
    )
    name = f"flex-{photo_a.entry.taken_on}-vs-{photo_b.entry.taken_on}.png"
    return Response(
        png,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/export/social.png")
def social_image(
    a: int,
    b: int,
    format: Literal["story", "post"] = "story",
    blur_face: bool = False,
    blur_background: bool = False,
    even_colours: bool = False,
    user: User = Depends(read_user),
    db: Session = Depends(get_db),
):
    """Before/after card sized for Instagram: story (9:16) or post (4:5)."""
    photo_a, photo_b = get_owned_photo(db, user, a), get_owned_photo(db, user, b)
    png = exports.social_png(
        db, user, photo_a, photo_b, Look(blur_face, blur_background, even_colours), format
    )
    name = f"flex-{format}-{photo_a.entry.taken_on}-{photo_b.entry.taken_on}.png"
    return Response(
        png,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/export/sheet.png")
def sheet_image(
    ids: str,
    blur_face: bool = False,
    blur_background: bool = False,
    even_colours: bool = False,
    columns: int | None = Query(None, ge=1, le=12),
    user: User = Depends(read_user),
    db: Session = Depends(get_db),
):
    """Contact sheet: 2 to 120 photos of one timeline (comma-separated photo ids), aligned,
    oldest first, with date and weight under each."""
    try:
        photo_ids = list(dict.fromkeys(int(i) for i in ids.split(",") if i.strip()))
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Invalid photo ids") from None
    if len(photo_ids) > exports.SHEET_MAX:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Choose 2 to {exports.SHEET_MAX} photos"
        )
    photos = sorted(
        (get_owned_photo(db, user, i) for i in photo_ids),
        key=lambda p: (p.entry.taken_on, p.entry.id),
    )
    png = exports.sheet_png(
        db, user, photos, Look(blur_face, blur_background, even_colours), columns
    )
    name = f"flex-{photos[0].entry.taken_on}-to-{photos[-1].entry.taken_on}.png"
    return Response(
        png,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/export/recap.png")
def recap_image(
    year: int = Query(ge=1970, le=2100),
    slot: Slot = Slot.front,
    blur_face: bool = False,
    blur_background: bool = False,
    even_colours: bool = False,
    user: User = Depends(read_user),
    db: Session = Depends(get_db),
):
    """Year in review: first and last photo of the year, sessions, changes, weight curve."""
    png = exports.recap_png(db, user, year, slot, Look(blur_face, blur_background, even_colours))
    return Response(
        png,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="flex-{year}-in-review.png"',
            "Cache-Control": "no-store",
        },
    )


class TimelapseIn(BaseModel):
    slot: Slot
    label: str | None = Field(default=None, max_length=64)
    start: date | None = None
    end: date | None = None
    format: Literal["gif", "mp4"] = "mp4"
    seconds: float = Field(default=0.5, ge=0.1, le=5)  # per photo
    # An animated Instagram card instead of the plain timelapse.
    card: Literal["story", "post"] | None = None
    blur_face: bool = False
    blur_background: bool = False
    even_colours: bool = False


class TimelapseJob(BaseModel):
    id: str
    status: str
    progress: float
    error: str | None = None
    url: str | None = None


def _job_out(job: exports.Job) -> TimelapseJob:
    url = f"/api/export/timelapse/{job.id}/file" if job.status == "done" else None
    return TimelapseJob(
        id=job.id, status=job.status, progress=round(job.progress, 3), error=job.error, url=url
    )


@router.post("/export/timelapse", response_model=TimelapseJob, status_code=202)
def start_timelapse(
    body: TimelapseIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    photos, reference = exports.timelapse_photos(
        db, user, body.slot, body.label, body.start, body.end
    )
    job = exports.start_timelapse(
        db,
        user,
        photos,
        reference,
        body.format,
        body.seconds,
        Look(body.blur_face, body.blur_background, body.even_colours),
        body.card,
    )
    return _job_out(job)


@router.get("/export/timelapse/{job_id}", response_model=TimelapseJob)
def timelapse_status(job_id: str, user: User = Depends(get_current_user)):
    return _job_out(exports.get_job(job_id, user.id))


@router.get("/export/timelapse/{job_id}/file")
def timelapse_file(job_id: str, user: User = Depends(get_current_user)):
    job = exports.get_job(job_id, user.id)
    if job.status != "done" or not job.path.is_file():
        from fastapi import HTTPException

        raise HTTPException(404, "Not ready")
    media = "image/gif" if job.path.suffix == ".gif" else "video/mp4"
    return FileResponse(
        job.path,
        media_type=media,
        filename=f"flex-timelapse{job.path.suffix}",
        headers={"Cache-Control": "no-store"},
    )
