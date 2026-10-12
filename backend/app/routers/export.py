"""Personal export: every photo (full size) and a CSV of the entries, as one ZIP."""

import csv
import io
import os
import re
import tempfile
import zipfile
from datetime import date

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from starlette.background import BackgroundTask

from app import storage
from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.models import Entry, Slot, User
from app.schemas import LB_PER_KG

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
    writer.writerow(["date", "weight_kg", "weight_lb", "body_fat_pct", "note", "photos"])
    tmp_dir = get_settings().data_dir / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=tmp_dir, suffix=".zip", delete=False)  # noqa: SIM115
    used: set[str] = set()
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
            kg = entry.weight_kg
            writer.writerow(
                [
                    entry.taken_on.isoformat(),
                    f"{kg:.2f}" if kg is not None else "",
                    f"{kg * LB_PER_KG:.2f}" if kg is not None else "",
                    f"{entry.body_fat_pct:.1f}" if entry.body_fat_pct is not None else "",
                    entry.note or "",
                    " ".join(names),
                ]
            )
        archive.writestr("entries.csv", rows.getvalue())
    tmp.close()

    filename = f"flex-export-{date.today().isoformat()}.zip"
    return FileResponse(
        tmp.name,
        media_type="application/zip",
        filename=filename,
        headers={"Cache-Control": "no-store"},
        background=BackgroundTask(os.unlink, tmp.name),
    )
