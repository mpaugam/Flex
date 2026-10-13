import re
import secrets
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import mailer, storage
from app.app_settings import has_users, registration_open
from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.models import User
from app.oidc import get_oauth
from app.ratelimit import login_failures, reset_requests
from app.schemas import (
    AccountDeletion,
    AuthConfig,
    Credentials,
    ForgotPassword,
    LoginRequest,
    PasswordChange,
    PasswordReset,
    SessionOut,
    UserOut,
    UserUpdate,
)
from app.security import (
    COOKIE_NAME,
    RESET_MINUTES,
    create_reset_token,
    create_token,
    hash_password,
    needs_rehash,
    reset_token_matches,
    reset_token_user,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def user_out(user: User) -> UserOut:
    return UserOut.model_validate(
        {
            **{c: getattr(user, c) for c in UserOut.model_fields if c != "has_password"},
            "has_password": user.password_hash is not None,
        }
    )


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=get_settings().session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=get_settings().cookie_secure,
        path="/",
    )


def start_session(response: Response, user: User, return_token: bool = False) -> SessionOut:
    token, expires = create_token(user.id, user.token_version)
    set_session_cookie(response, token)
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
        password_reset_email=settings.email_enabled,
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
        if field == "email":
            value = value or None
            if value and db.scalar(select(User.id).where(User.email == value, User.id != user.id)):
                raise HTTPException(status.HTTP_409_CONFLICT, EMAIL_TAKEN)
        setattr(user, field, value)
    if user.email is None:
        user.email_reminders = False
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, EMAIL_TAKEN) from None
    return user_out(user)


EMAIL_TAKEN = "Email already used by another account"


@router.post("/me/delete", status_code=status.HTTP_204_NO_CONTENT)
def delete_me(
    body: AccountDeletion,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete your own account, its photos and its data. Confirmed with the password (or,
    for a single sign-on account, the username). When the administrator leaves, the oldest
    remaining account becomes administrator."""
    if user.password_hash is not None:
        if not verify_password(user.password_hash, body.password or ""):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Wrong password")
    elif (body.username or "").strip().lower() != user.username:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Type your username to confirm")
    user_id, was_admin = user.id, user.is_admin
    db.delete(user)
    db.flush()
    if was_admin and not db.scalar(select(func.count()).where(User.is_admin)):
        heir = db.scalar(select(User).order_by(User.created_at, User.id).limit(1))
        if heir is not None:
            heir.is_admin = True
    db.commit()
    storage.delete_user_files(user_id)
    response.delete_cookie(COOKIE_NAME, path="/")


# --- Password reset: by email when SMTP is configured, else with a link from the admin ---


def reset_path(user: User) -> tuple[str, datetime]:
    """The reset link, relative to the app. The token stays in the URL fragment, so it
    never reaches a server or proxy log."""
    token, expires = create_reset_token(user.id, user.password_hash)
    return f"/reset#token={token}", expires


@router.post("/forgot", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(
    body: ForgotPassword,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict:
    """Email a reset link to the account's address. The answer is the same whether or not
    the account exists or has an email, so it reveals nothing."""
    settings = get_settings()
    if not settings.email_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Password reset by email is not set up")
    client = request.client.host if request.client else "unknown"
    if reset_requests.is_limited(client):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts, try later")
    reset_requests.hit(client)
    login = body.login.strip().lower()
    user = db.scalar(select(User).where((User.username == login) | (User.email == login)))
    if user is not None and user.email:
        path, _ = reset_path(user)
        link = settings.public_url.rstrip("/") + path
        background.add_task(
            mailer.send,
            user.email,
            "Reset your Flex password",
            f"Hello {user.username},\n\n"
            "Someone asked to reset the password of your Flex account. To choose a new one, "
            f"open this link within {RESET_MINUTES} minutes:\n\n{link}\n\n"
            "If it was not you, ignore this message: your password stays the same.\n",
        )
    return {"detail": "If the account has an email address, a link is on its way"}


@router.post("/reset", response_model=SessionOut)
def reset_password(
    body: PasswordReset, response: Response, db: Session = Depends(get_db)
) -> SessionOut:
    decoded = reset_token_user(body.token)
    user = db.get(User, decoded[0]) if decoded else None
    if user is None or not reset_token_matches(decoded[1], user.password_hash):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "This link has expired or was already used"
        )
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # signs out every session
    db.commit()
    return start_session(response, user)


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
