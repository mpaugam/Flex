from pathlib import PurePosixPath
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app import import_service, restore, storage
from app.db import get_db
from app.deps import get_current_user
from app.models import ImportItem, ImportStatus, User
from app.routers.photos import IMMUTABLE
from app.schemas import (
    ImportBatchOut,
    ImportBatchSummary,
    ImportCommitIn,
    ImportCommitOut,
    ImportConflict,
    ImportItemOut,
    PhotoUrls,
)

router = APIRouter(prefix="/api/imports", tags=["imports"])


def _item_out(item: ImportItem) -> ImportItemOut:
    urls = None
    if item.file_id:
        base = f"/api/imports/items/{item.id}/img?v={item.file_id}&size="
        urls = PhotoUrls(thumb=base + "thumb", display=base + "display", full=base + "full")
    return ImportItemOut(
        id=item.id,
        name=PurePosixPath(item.original_name).name,
        status=item.status.value,
        error=item.error,
        aspect=item.width / item.height if item.width and item.height else None,
        taken_on=item.exif_taken_at.date() if item.exif_taken_at else None,
        urls=urls,
    )


def _batch_out(batch: str, items: list[ImportItem]) -> ImportBatchOut:
    done = all(i.status != ImportStatus.pending for i in items)
    return ImportBatchOut(batch=batch, done=done, items=[_item_out(i) for i in items])


class RestoreJobOut(BaseModel):
    id: str
    state: Literal["running", "done", "failed"]
    total: int
    done: int
    created_entries: int
    updated_entries: int
    photos: int
    skipped: list[str]
    error: str | None


def _job_out(job: restore.RestoreJob) -> RestoreJobOut:
    return RestoreJobOut(
        **{name: getattr(job, name) for name in RestoreJobOut.model_fields if name != "skipped"},
        skipped=job.skipped[:200],
    )


@router.post("/restore", response_model=RestoreJobOut, status_code=status.HTTP_202_ACCEPTED)
def start_restore(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Restore a Flex backup (the ZIP from Settings, Your data). Runs in the background:
    poll the job. Under /api/imports for the web server's large upload limit."""
    return _job_out(restore.start(db, user, file))


@router.get("/restore/{job_id}", response_model=RestoreJobOut)
def restore_status(job_id: str, user: User = Depends(get_current_user)):
    job = restore.get_job(job_id, user.id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restore not found")
    return _job_out(job)


@router.post("", response_model=ImportBatchOut, status_code=status.HTTP_201_CREATED)
def upload_archive(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload a ZIP of photos. They are processed in the background: poll the batch."""
    batch = import_service.start_import(db, user, file)
    background.add_task(import_service.process_batch_task, batch, user.id)
    return _batch_out(batch, import_service.batch_items(db, user, batch))


@router.get("", response_model=list[ImportBatchSummary])
def list_imports(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Unfinished imports, so sorting can resume later."""
    ready = func.sum(case((ImportItem.status == ImportStatus.ready, 1), else_=0))
    created = func.min(ImportItem.created_at)
    rows = db.execute(
        select(ImportItem.batch, created, func.count(), ready)
        .where(ImportItem.user_id == user.id)
        .group_by(ImportItem.batch)
        .order_by(created.desc())
    ).all()
    return [
        ImportBatchSummary(batch=b, created_at=c, total=total, ready=int(r or 0))
        for b, c, total, r in rows
    ]


@router.get("/{batch}", response_model=ImportBatchOut)
def get_import(batch: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _batch_out(batch, import_service.batch_items(db, user, batch))


@router.post("/{batch}/commit", response_model=ImportCommitOut)
def commit_import(
    batch: str,
    body: ImportCommitIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create the entries from the user's choices. Photos with a conflict stay in the import."""
    assignments = [
        import_service.Assignment(a.id, a.slot, a.taken_on, a.bonus_label) for a in body.assignments
    ]
    result = import_service.commit(db, user, batch, assignments)
    return ImportCommitOut(
        created_entries=result.created_entries,
        updated_entries=result.updated_entries,
        photos=result.photos,
        skipped=result.skipped,
        conflicts=[
            ImportConflict(id=i, name=PurePosixPath(n).name, reason=r)
            for i, n, r in result.conflicts
        ],
    )


@router.delete("/{batch}", status_code=status.HTTP_204_NO_CONTENT)
def discard_import(
    batch: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    import_service.discard(db, user, batch)


@router.get("/items/{item_id}/img")
def import_image(
    item_id: int,
    size: Literal["thumb", "display", "full"] = "display",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.scalar(
        select(ImportItem).where(ImportItem.id == item_id, ImportItem.user_id == user.id)
    )
    if item is None or not item.file_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo not found")
    path = storage.variant_path(user.id, item.file_id, size)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Image file is missing")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": IMMUTABLE})
