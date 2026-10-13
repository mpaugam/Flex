"""Photo session reminder, derived from the data: nothing is stored but the interval."""

import calendar
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import Entry, Photo, ReminderInterval, User

router = APIRouter(prefix="/api/reminders", tags=["reminders"])


class ReminderStatus(BaseModel):
    interval: ReminderInterval
    due: bool
    last_entry_on: date | None
    next_due_on: date | None
    # Hour (0-23) the last sessions were usually shot at, from the photos' capture time:
    # same hour means the same light, which matters for comparisons.
    usual_hour: int | None = None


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
    out = reminder_status(last, user.reminder_interval, date.today())
    times = db.scalars(
        select(Photo.exif_taken_at)
        .join(Entry)
        .where(Entry.user_id == user.id, Photo.exif_taken_at.is_not(None))
        .order_by(Entry.taken_on.desc())
        .limit(40)
    ).all()
    out.usual_hour = usual_hour(times)
    return out


def usual_hour(times: list[datetime]) -> int | None:
    """Median capture hour, when at least 3 photos have one and they agree within about
    two hours (otherwise there is no habit to recall)."""
    minutes = sorted(t.hour * 60 + t.minute for t in times)
    if len(minutes) < 3:
        return None
    median = minutes[len(minutes) // 2]
    close = sum(abs(m - median) <= 120 for m in minutes)
    return median // 60 if close >= len(minutes) * 0.6 else None
