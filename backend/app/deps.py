from collections.abc import Callable
from datetime import timedelta

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.access_tokens import (
    LAST_USED_EVERY_SECONDS,
    MEASUREMENTS_WRITE,
    READ,
    hash_token,
    is_access_token,
    is_expired,
    parse_scopes,
)
from app.db import get_db
from app.models import AccessToken, User, utcnow
from app.ratelimit import access_token_failures, access_token_requests
from app.security import COOKIE_NAME, decode_token


def _token_from_request(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() == "bearer" and value:
        return value.strip()
    return request.cookies.get(COOKIE_NAME)


def _session_user(token: str | None, db: Session) -> User:
    decoded = decode_token(token) if token else None
    user = db.get(User, decoded[0]) if decoded else None
    if user is None or user.token_version != decoded[1]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """The signed-in user (web cookie or app session token). Personal access tokens are
    refused here: an endpoint accepts them only through token_or_session."""
    token = _token_from_request(request)
    if is_access_token(token):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Access tokens cannot use this endpoint")
    return _session_user(token, db)


def _access_token_user(request: Request, token: str, scope: str, db: Session) -> User:
    client = request.client.host if request.client else "unknown"
    if access_token_failures.is_limited(client):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts, try later")
    row = db.scalar(select(AccessToken).where(AccessToken.token_hash == hash_token(token)))
    now = utcnow()
    if row is None or is_expired(row.expires_at, now):
        access_token_failures.hit(client)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired access token")
    if scope not in parse_scopes(row.scopes):
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"This token lacks the {scope} scope")
    key = str(row.id)
    if access_token_requests.is_limited(key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests, slow down")
    access_token_requests.hit(key)
    if row.last_used_at is None or now - row.last_used_at > timedelta(
        seconds=LAST_USED_EVERY_SECONDS
    ):
        row.last_used_at = now
        db.commit()
    request.state.access_token = row
    return row.user


def token_or_session(scope: str) -> Callable[..., User]:
    """A dependency for the endpoints open to personal access tokens with [scope]; a signed-in
    session is accepted as always. Every query stays scoped to the returned user."""

    def dependency(request: Request, db: Session = Depends(get_db)) -> User:
        token = _token_from_request(request)
        if is_access_token(token):
            return _access_token_user(request, token, scope, db)
        return _session_user(token, db)

    return dependency


# The endpoints open to access tokens, by scope.
read_user = token_or_session(READ)
measurements_writer = token_or_session(MEASUREMENTS_WRITE)


def by_access_token(request: Request) -> bool:
    """Whether this request was authenticated with a personal access token."""
    return getattr(request.state, "access_token", None) is not None


def get_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin only")
    return user
