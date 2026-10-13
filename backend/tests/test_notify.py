"""Email reminders and the calendar event."""

from datetime import date, datetime

from app import mailer, notify
from app.db import get_sessionmaker
from app.models import User
from tests.conftest import register


def _setup(client, monkeypatch, interval="weekly"):
    from app import config

    monkeypatch.setenv("SMTP_HOST", "smtp.example.org")
    monkeypatch.setenv("SMTP_FROM", "flex@example.org")
    monkeypatch.setenv("PUBLIC_URL", "https://flex.example.org")
    config.get_settings.cache_clear()
    sent = []
    monkeypatch.setattr(mailer, "send", lambda to, subject, body: sent.append((to, body)) or True)
    register(client, "alice")
    client.patch(
        "/api/auth/me",
        json={"email": "alice@example.org", "email_reminders": True, "reminder_interval": interval},
    )
    return sent


def test_reminder_is_sent_once_per_due_period(client, monkeypatch):
    sent = _setup(client, monkeypatch)
    client.post("/api/entries", data={"taken_on": "2026-03-01"})

    assert notify.send_due(datetime(2026, 3, 5, 12)) == 0  # not due yet
    assert notify.send_due(datetime(2026, 3, 8, 7)) == 0  # due, but too early in the day
    assert notify.send_due(datetime(2026, 3, 8, 12)) == 1
    assert "7 days ago" in sent[0][1]
    assert "https://flex.example.org" in sent[0][1]
    assert notify.send_due(datetime(2026, 3, 9, 12)) == 0  # already reminded

    # A new session starts a new period.
    client.post("/api/entries", data={"taken_on": "2026-03-10"})
    assert notify.send_due(datetime(2026, 3, 17, 12)) == 1


def test_no_reminder_when_off_or_failed(client, monkeypatch):
    _setup(client, monkeypatch)
    client.post("/api/entries", data={"taken_on": "2026-03-01"})
    monkeypatch.setattr(mailer, "send", lambda *a: False)
    assert notify.send_due(datetime(2026, 3, 8, 12)) == 0
    with get_sessionmaker()() as db:
        assert db.get(User, 1).reminder_emailed_on is None  # retried next hour
    client.patch("/api/auth/me", json={"email_reminders": False})
    monkeypatch.setattr(mailer, "send", lambda *a: True)
    assert notify.send_due(datetime(2026, 3, 8, 13)) == 0


def test_no_reminder_without_smtp(client):
    register(client, "alice")
    client.patch("/api/auth/me", json={"email": "alice@example.org", "email_reminders": True})
    assert notify.send_due(datetime(2026, 3, 8, 12)) == 0


def test_calendar_event(client):
    register(client, "alice")
    client.patch("/api/auth/me", json={"reminder_interval": "biweekly"})
    client.post("/api/entries", data={"taken_on": date.today().isoformat()})
    response = client.get("/api/reminders/calendar.ics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/calendar")
    text = response.text
    assert "RRULE:FREQ=WEEKLY;INTERVAL=2\r\n" in text
    assert "BEGIN:VEVENT" in text and text.endswith("END:VCALENDAR\r\n")
    assert "T100000" in text  # 10:00 without a usual photo hour
