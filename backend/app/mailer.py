"""Outgoing mail through the instance's own SMTP server (SMTP_* settings). Only password
reset links are sent."""

import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.config import get_settings

log = logging.getLogger(__name__)


def send(to: str, subject: str, body: str) -> bool:
    """Send a plain text message; False when it failed. Errors are logged, never raised:
    the caller has often already answered the request."""
    settings = get_settings()
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to
    message["Subject"] = subject
    # Plain 7-bit text when possible, so links stay intact even in a raw view.
    plain = body.isascii() and all(len(line) < 990 for line in body.splitlines())
    message.set_content(body, cte="7bit" if plain else None)
    try:
        if settings.smtp_security == "ssl":
            server = smtplib.SMTP_SSL(
                settings.smtp_host,
                settings.smtp_port,
                context=ssl.create_default_context(),
                timeout=30,
            )
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30)
        with server:
            if settings.smtp_security == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password or "")
            server.send_message(message)
        return True
    except (OSError, smtplib.SMTPException):
        log.exception("Sending mail failed")
        return False
