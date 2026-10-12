from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.app_settings import REGISTRATION_OPEN, registration_open, set_value
from app.db import get_db
from app.deps import get_admin
from app.models import User
from app.schemas import AdminSettings, AdminUserOut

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


@router.get("/users", response_model=list[AdminUserOut])
def list_users(_: User = Depends(get_admin), db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.created_at)).all()


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, admin: User = Depends(get_admin), db: Session = Depends(get_db)):
    if user_id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot delete your own account here")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    db.delete(user)
    db.commit()
    # TODO(step 2): also delete DATA_DIR/photos/<user_id>/ once the photo pipeline exists.
