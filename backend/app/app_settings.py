"""Instance settings stored in the database. The DB value wins over the env default once set."""

from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AppSetting, User

REGISTRATION_OPEN = "registration_open"


def get_value(db: Session, key: str, default: Any) -> Any:
    row = db.get(AppSetting, key)
    return default if row is None else row.value


def set_value(db: Session, key: str, value: Any) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value))
    else:
        row.value = value


def has_users(db: Session) -> bool:
    return bool(db.scalar(select(exists().where(User.id.is_not(None)))))


def registration_open(db: Session) -> bool:
    # Always open while there is no account, otherwise nobody could become admin.
    if not has_users(db):
        return True
    return bool(get_value(db, REGISTRATION_OPEN, get_settings().allow_registration))
