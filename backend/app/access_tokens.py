"""Personal access tokens: long-lived Bearer tokens for scripts and assistants.

A token is "flexpat_" followed by 43 random URL-safe characters (256 bits). It is shown once,
at creation; the database keeps only its SHA-256, which is enough for a random secret of that
size (a slow hash such as Argon2 protects guessable passwords, not random keys).

Access is denied by default: get_current_user refuses these tokens, so every endpoint stays
closed to them unless it asks for a scope through deps.token_or_session. A forgotten endpoint
is therefore closed, never open by mistake.
"""

import hashlib
import secrets
from datetime import datetime

PREFIX = "flexpat_"
READ = "read"
MEASUREMENTS_WRITE = "measurements:write"
SCOPES = (READ, MEASUREMENTS_WRITE)
MAX_PER_USER = 20
# last_used_at is written at most this often, so a busy token does not write on every request.
LAST_USED_EVERY_SECONDS = 60
SHOWN_PREFIX_LENGTH = len(PREFIX) + 4


def is_access_token(token: str | None) -> bool:
    return bool(token) and token.startswith(PREFIX)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> tuple[str, str, str]:
    """(token, its hash, the prefix shown in the list)."""
    token = PREFIX + secrets.token_urlsafe(32)
    return token, hash_token(token), token[:SHOWN_PREFIX_LENGTH]


def parse_scopes(scopes: str) -> set[str]:
    return set(scopes.split())


def is_expired(expires_at: datetime | None, now: datetime) -> bool:
    return expires_at is not None and expires_at <= now
