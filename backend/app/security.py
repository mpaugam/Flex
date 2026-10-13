"""Password hashing, JWT sessions and the instance secret key."""

import hashlib
import logging
import os
import secrets
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import get_settings

JWT_ALGORITHM = "HS256"
COOKIE_NAME = "flex_session"

_hasher = PasswordHasher()
# Verified against when the username does not exist, so a login attempt takes
# the same time whether or not the account exists.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and bool(password_hash)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


@lru_cache
def get_secret_key() -> str:
    """SECRET_KEY from the environment, else a key generated once and kept in the data volume."""
    settings = get_settings()
    if settings.secret_key:
        if len(settings.secret_key) < 32:
            logging.getLogger(__name__).warning(
                "SECRET_KEY is shorter than 32 characters: use a longer random value"
            )
        return settings.secret_key
    path = settings.data_dir / "secret_key"
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    key = secrets.token_urlsafe(48)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(key)
    return key


def create_token(user_id: int, token_version: int) -> tuple[str, datetime]:
    expires = datetime.now(UTC) + timedelta(days=get_settings().session_days)
    payload = {"sub": str(user_id), "ver": token_version, "exp": expires}
    return jwt.encode(payload, get_secret_key(), algorithm=JWT_ALGORITHM), expires


def _payload(token: str) -> dict | None:
    try:
        return jwt.decode(
            token, get_secret_key(), algorithms=[JWT_ALGORITHM], options={"require": ["exp"]}
        )
    except jwt.PyJWTError:
        return None


def decode_token(token: str) -> tuple[int, int] | None:
    """Return (user_id, token_version), or None if the token is invalid or expired."""
    payload = _payload(token)
    try:
        if payload is None or payload.get("purpose"):
            return None
        return int(payload["sub"]), int(payload["ver"])
    except (KeyError, ValueError, TypeError):
        return None


def refreshed_token(token: str) -> tuple[str, datetime] | None:
    """A new session token when this valid one has used up half its lifetime, else None.

    Sessions slide: a client in use (the phone's background sync included) never reaches
    the end of its session, while one left unused for SESSION_DAYS has to sign in again. A
    revoked token (older token_version) stays revoked, since the new one keeps its version."""
    payload = _payload(token)
    decoded = decode_token(token) if payload else None
    if decoded is None:
        return None
    left = payload["exp"] - datetime.now(UTC).timestamp()
    if left > get_settings().session_days * 86400 / 2:
        return None
    return create_token(*decoded)


# --- Password reset links ---

RESET_MINUTES = 60


def _password_fingerprint(password_hash: str | None) -> str:
    return hashlib.sha256((password_hash or "").encode()).hexdigest()[:16]


def create_reset_token(user_id: int, password_hash: str | None) -> tuple[str, datetime]:
    """A link token valid for an hour and only once: it carries a fingerprint of the
    current password hash, which the reset changes."""
    expires = datetime.now(UTC) + timedelta(minutes=RESET_MINUTES)
    payload = {
        "sub": str(user_id),
        "purpose": "reset",
        "pw": _password_fingerprint(password_hash),
        "exp": expires,
    }
    return jwt.encode(payload, get_secret_key(), algorithm=JWT_ALGORITHM), expires


def reset_token_user(token: str) -> tuple[int, str] | None:
    """(user_id, password fingerprint) of a valid reset token."""
    payload = _payload(token)
    try:
        if payload is None or payload.get("purpose") != "reset":
            return None
        return int(payload["sub"]), str(payload["pw"])
    except (KeyError, ValueError, TypeError):
        return None


def reset_token_matches(fingerprint: str, password_hash: str | None) -> bool:
    return secrets.compare_digest(fingerprint, _password_fingerprint(password_hash))
