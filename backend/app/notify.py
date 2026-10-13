"""Photo session reminders by email: once an hour, users who turned them on and whose next
session is due get one message per due period (SMTP settings and PUBLIC_URL needed)."""

import logging
import threading
from datetime import date, datetime

from sqlalchemy import func, select

from app import mailer
from app.config import get_settings
from app.db import get_sessionmaker
from app.models import Entry, ReminderInterval, User

log = logging.getLogger(__name__)
FIRST_DELAY = 120  # seconds after start
INTERVAL = 3600
SEND_FROM_HOUR = 9  # local time of the server: no reminder in the middle of the night

_stop = threading.Event()


def due_reminders(db, today: date) -> list[tuple[User, date | None]]:
    """(user, last session day) of everyone to remind today."""
    from app.routers.reminders import reminder_status

    users = db.scalars(
        select(User).where(
            User.email_reminders.is_(True),
            User.email.is_not(None),
            User.reminder_interval != ReminderInterval.off,
        )
    ).all()
    out = []
    for user in users:
        last = db.scalar(select(func.max(Entry.taken_on)).where(Entry.user_id == user.id))
        status = reminder_status(last, user.reminder_interval, today)
        if not status.due:
            continue
        # One message per due period: none yet since the session became due.
        period_start = status.next_due_on or user.created_at.date()
        if user.reminder_emailed_on is not None and user.reminder_emailed_on >= period_start:
            continue
        out.append((user, last))
    return out


def message(user: User, last: date | None, today: date) -> tuple[str, str]:
    url = (get_settings().public_url or "").rstrip("/")
    if last is None:
        lead = "Time for your first Flex photo session."
    else:
        days = (today - last).days
        lead = f"Your last Flex photo session was {days} days ago: time for the next one."
    body = (
        f"Hello {user.username},\n\n{lead}\n\n"
        "Same place, same light, same camera height as last time.\n\n"
        f"{url}\n\n"
        "You get this message because email reminders are on in Flex's settings.\n"
    )
    return "Time for your progress photos", body


def send_due(now: datetime | None = None) -> int:
    """Send today's reminders; returns how many were sent."""
    if not get_settings().email_enabled:
        return 0
    now = now or datetime.now()
    if now.hour < SEND_FROM_HOUR:
        return 0
    today = now.date()
    sent = 0
    with get_sessionmaker()() as db:
        for user, last in due_reminders(db, today):
            subject, body = message(user, last, today)
            if mailer.send(user.email, subject, body):
                user.reminder_emailed_on = today
                db.commit()
                sent += 1
    return sent


def _loop() -> None:
    if _stop.wait(FIRST_DELAY):
        return
    while True:
        try:
            send_due()
        except Exception:
            log.exception("Sending reminders failed")
        if _stop.wait(INTERVAL):
            return


def start() -> None:
    _stop.clear()
    threading.Thread(target=_loop, name="flex-reminders", daemon=True).start()


def stop() -> None:
    _stop.set()
