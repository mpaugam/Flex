import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.app_settings import has_users, registration_open
from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.models import User
from app.oidc import get_oauth
from app.ratelimit import login_failures
from app.schemas import (
    AuthConfig,
    Credentials,
    LoginRequest,
    PasswordChange,
    SessionOut,
    UserOut,
    UserUpdate,
)
from app.security import COOKIE_NAME, create_token, hash_password, needs_rehash, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


def user_out(user: User) -> UserOut:
    return UserOut.model_validate(
        {
            **{c: getattr(user, c) for c in UserOut.model_fields if c != "has_password"},
            "has_password": user.password_hash is not None,
        }
    )


def start_session(response: Response, user: User, return_token: bool = False) -> SessionOut:
    token, expires = create_token(user.id, user.token_version)
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=get_settings().session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=get_settings().cookie_secure,
        path="/",
    )
    if return_token:
        return SessionOut(user=user_out(user), access_token=token, expires_at=expires)
    return SessionOut(user=user_out(user))


def create_user(
    db: Session, username: str, password_hash: str | None, oidc_sub: str | None = None
) -> User:
    # The first account becomes admin.
    user = User(
        username=username,
        password_hash=password_hash,
        oidc_sub=oidc_sub,
        is_admin=not has_users(db),
    )
    db.add(user)
    db.commit()
    # Two sign-ups at once on a fresh instance both saw no users: only the first stays admin.
    if user.is_admin and db.scalar(select(func.min(User.id))) != user.id:
        user.is_admin = False
        db.commit()
    return user


@router.get("/config", response_model=AuthConfig)
def auth_config(db: Session = Depends(get_db)) -> AuthConfig:
    settings = get_settings()
    return AuthConfig(
        registration_open=registration_open(db),
        oidc_enabled=settings.oidc_enabled,
        share_links_enabled=settings.share_links_enabled,
    )


@router.post("/register", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
def register(body: Credentials, response: Response, db: Session = Depends(get_db)) -> SessionOut:
    if not registration_open(db):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Registration is closed")
    if db.scalar(select(User.id).where(User.username == body.username)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already taken")
    try:
        user = create_user(db, body.username, hash_password(body.password))
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already taken") from None
    return start_session(response, user)


@router.post("/login", response_model=SessionOut)
def login(
    body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)
) -> SessionOut:
    username = body.username.strip().lower()
    client = request.client.host if request.client else "unknown"
    key = f"{client}|{username}"
    if login_failures.is_limited(key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts, try later")

    user = db.scalar(select(User).where(User.username == username))
    if user is None or not verify_password(user.password_hash, body.password):
        login_failures.hit(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password")

    login_failures.reset(key)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
        db.commit()
    return start_session(response, user, body.return_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(
    response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> None:
    user.token_version += 1
    db.add(user)
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return user_out(user)


@router.patch("/me", response_model=UserOut)
def update_me(
    body: UserUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> UserOut:
    for field in body.model_fields_set:
        value = getattr(body, field)
        if value is None and field != "height_cm":
            continue
        setattr(user, field, value)
    db.add(user)
    db.commit()
    return user_out(user)


@router.post("/password", response_model=SessionOut)
def change_password(
    body: PasswordChange,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SessionOut:
    if user.password_hash is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "This account signs in with single sign-on"
        )
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is wrong")
    user.password_hash = hash_password(body.new_password)
    # Log out every other session, keep this one.
    user.token_version += 1
    db.add(user)
    db.commit()
    return start_session(response, user)


# --- OIDC (enabled only when OIDC_ISSUER, OIDC_CLIENT_ID and OIDC_CLIENT_SECRET are set) ---


def _oidc_or_404():
    oauth = get_oauth()
    if oauth is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Single sign-on is not configured")
    return oauth


def _redirect_uri(request: Request) -> str:
    base = get_settings().public_url
    if base:
        return base.rstrip("/") + "/api/auth/oidc/callback"
    return str(request.url_for("oidc_callback"))


def _username_from_claims(db: Session, claims: dict) -> str:
    raw = claims.get("preferred_username") or claims.get("email", "").split("@")[0] or "user"
    base = re.sub(r"[^a-z0-9_.-]", "", raw.lower())[:24]
    if len(base) < 3:
        base = f"user{base}"
    candidate = base
    while db.scalar(select(func.count()).where(User.username == candidate)):
        candidate = f"{base}-{secrets.token_hex(2)}"
    return candidate


@router.get("/oidc/login")
async def oidc_login(request: Request):
    oauth = _oidc_or_404()
    return await oauth.oidc.authorize_redirect(request, _redirect_uri(request))


@router.get("/oidc/callback", name="oidc_callback")
async def oidc_callback(request: Request, db: Session = Depends(get_db)):
    oauth = _oidc_or_404()
    try:
        token = await oauth.oidc.authorize_access_token(request)
    except Exception:
        return RedirectResponse("/login?error=sso", status_code=status.HTTP_303_SEE_OTHER)
    claims = token.get("userinfo") or {}
    sub = claims.get("sub")
    if not sub:
        return RedirectResponse("/login?error=sso", status_code=status.HTTP_303_SEE_OTHER)

    user = db.scalar(select(User).where(User.oidc_sub == sub))
    if user is None:
        if not registration_open(db):
            return RedirectResponse(
                "/login?error=registration_closed", status_code=status.HTTP_303_SEE_OTHER
            )
        user = create_user(db, _username_from_claims(db, claims), None, oidc_sub=sub)

    redirect = RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)
    start_session(redirect, user)
    return redirect
