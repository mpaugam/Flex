from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import backup, storage
from app.app_settings import REGISTRATION_OPEN, registration_open, set_value
from app.db import get_db
from app.deps import get_admin
from app.models import User
from app.routers.auth import reset_path
from app.schemas import AdminSettings, AdminUserOut, ResetLinkOut

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/settings", response_model=AdminSettings)
def get_admin_settings(_: User = Depends(get_admin), db: Session = Depends(get_db)):
    return AdminSettings(registration_open=registration_open(db))


@router.put("/settings", response_model=AdminSettings)
def put_admin_settings(
    body: AdminSettings, _: User = Depends(get_admin), db: Session = Depends(get_db)
):
    set_value(db, REGISTRATION_OPEN, body.registration_open)
    db.commit()
    return AdminSettings(registration_open=registration_open(db))


class BackupOut(BaseModel):
    name: str
    size: int


@router.get("/backups", response_model=list[BackupOut])
def list_backups(_: User = Depends(get_admin)):
    """Daily database snapshots in the data folder, newest first."""
    return [BackupOut(name=p.name, size=p.stat().st_size) for p in backup.list_backups()]


@router.get("/users", response_model=list[AdminUserOut])
def list_users(_: User = Depends(get_admin), db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.created_at)).all()


@router.post("/users/{user_id}/reset-link", response_model=ResetLinkOut)
def user_reset_link(user_id: int, _: User = Depends(get_admin), db: Session = Depends(get_db)):
    """A one-time password reset link for a user who forgot theirs, to hand over yourself
    (works without email). It expires after an hour and stops working once used."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    path, expires = reset_path(user)
    return ResetLinkOut(path=path, expires_at=expires)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, admin: User = Depends(get_admin), db: Session = Depends(get_db)):
    if user_id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot delete your own account here")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    db.delete(user)
    db.commit()
    storage.delete_user_files(user_id)
