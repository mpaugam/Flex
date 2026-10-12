"""Photo session reminder, derived from the data: nothing is stored but the interval."""

import calendar
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import Entry, ReminderInterval, User

router = APIRouter(prefix="/api/reminders", tags=["reminders"])


class ReminderStatus(BaseModel):
    interval: ReminderInterval
    due: bool
    last_entry_on: date | None
    next_due_on: date | None


def add_month(day: date) -> date:
    """Same day next month, clamped to the month's length (31 Jan -> 28 or 29 Feb)."""
    year, month = (day.year + 1, 1) if day.month == 12 else (day.year, day.month + 1)
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def next_due(last: date, interval: ReminderInterval) -> date | None:
    if interval == ReminderInterval.weekly:
        return last + timedelta(days=7)
    if interval == ReminderInterval.biweekly:
        return last + timedelta(days=14)
    if interval == ReminderInterval.monthly:
        return add_month(last)
    return None


def reminder_status(last: date | None, interval: ReminderInterval, today: date) -> ReminderStatus:
    if interval == ReminderInterval.off:
        return ReminderStatus(interval=interval, due=False, last_entry_on=last, next_due_on=None)
    if last is None:  # no entry yet: invite the first one
        return ReminderStatus(interval=interval, due=True, last_entry_on=None, next_due_on=None)
    due_on = next_due(last, interval)
    return ReminderStatus(
        interval=interval, due=today >= due_on, last_entry_on=last, next_due_on=due_on
    )


@router.get("/status", response_model=ReminderStatus)
def status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    last = db.scalar(select(func.max(Entry.taken_on)).where(Entry.user_id == user.id))
    return reminder_status(last, user.reminder_interval, date.today())
