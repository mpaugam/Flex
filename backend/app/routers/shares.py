"""Read-only share links (off unless SHARE_LINKS_ENABLED=true).

A link shows one comparison or one timelapse, nothing else: no username, no other photo.
It has a mandatory expiry, can be revoked, and dies with any photo it covers. Media are
rendered server side, blurred when asked, so an unblurred face never leaves for a blurred
link. Public responses are not indexed nor cached, and are rate limited per client.
"""

import secrets
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import exports
from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.models import Entry, Photo, ShareKind, ShareLink, Slot, User
from app.photo_service import get_owned_photo
from app.ratelimit import RateLimiter
from app.render import Look

router = APIRouter(prefix="/api", tags=["shares"])

EXPIRY_DAYS = (1, 7, 30)
PUBLIC_HEADERS = {
    "X-Robots-Tag": "noindex, nofollow",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
}
public_hits = RateLimiter(max_events=120, window_seconds=60)


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _require_enabled() -> None:
    if not get_settings().share_links_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Share links are disabled")


class ShareIn(BaseModel):
    kind: ShareKind
    expires_days: int = Field(description="1, 7 or 30")
    blur_face: bool = True
    blur_background: bool = False
    even_colours: bool = False
    # compare: a and b, or photo_ids for a contact sheet (2 to 36 photos of one timeline)
    a: int | None = None
    b: int | None = None
    photo_ids: list[int] | None = Field(default=None, max_length=120)
    columns: int | None = Field(default=None, ge=1, le=12)  # contact sheet layout
    # timelapse
    slot: Slot | None = None
    start: date | None = None
    end: date | None = None
    format: Literal["gif", "mp4"] = "mp4"
    seconds: float = Field(default=0.5, ge=0.1, le=5)  # per photo


class ShareOut(BaseModel):
    id: int
    kind: ShareKind
    url: str
    created_at: datetime
    expires_at: datetime
    blur_face: bool
    summary: str


def _summary(link: ShareLink) -> str:
    p = link.params
    if link.kind == ShareKind.compare and p.get("photos", 2) > 2:
        return f"{p.get('slot', '')} contact sheet · {p['photos']} photos"
    if link.kind == ShareKind.compare:
        return f"{p.get('slot', '')} · {p.get('date_a', '')} vs {p.get('date_b', '')}"
    return f"{p.get('slot', '')} timelapse · {p.get('photos', 0)} photos"


def _out(link: ShareLink) -> ShareOut:
    return ShareOut(
        id=link.id,
        kind=link.kind,
        url=f"/s/{link.token}",
        created_at=link.created_at,
        expires_at=link.expires_at,
        blur_face=bool(link.params.get("blur_face")),
        summary=_summary(link),
    )


@router.post("/shares", response_model=ShareOut, status_code=status.HTTP_201_CREATED)
def create_share(
    body: ShareIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    _require_enabled()
    if body.expires_days not in EXPIRY_DAYS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Expiry must be 1, 7 or 30 days")
    if body.kind == ShareKind.compare:
        if body.photo_ids:
            chosen = sorted(
                {i: get_owned_photo(db, user, i) for i in body.photo_ids}.values(),
                key=lambda p: (p.entry.taken_on, p.entry.id),
            )
        elif body.a is not None and body.b is not None:
            chosen = [get_owned_photo(db, user, body.a), get_owned_photo(db, user, body.b)]
        else:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose two photos")
        # Render now: refuses early (other slot, blur impossible) and fills nothing public.
        exports.sheet_png(db, user, chosen, _look(body), body.columns)
        params = {
            "photo_ids": [p.id for p in chosen],
            "file_ids": [p.file_id for p in chosen],
            "slot": chosen[0].slot.value,
            "date_a": chosen[0].entry.taken_on.isoformat(),
            "date_b": chosen[-1].entry.taken_on.isoformat(),
            "photos": len(chosen),
            "columns": body.columns,
        }
    else:
        if body.slot is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose a slot")
        photos, reference = exports.timelapse_photos(
            db, user, body.slot, None, body.start, body.end
        )
        exports.start_timelapse(db, user, photos, reference, body.format, body.seconds, _look(body))
        params = {
            "photo_ids": [p.id for p in photos],
            "file_ids": [p.file_id for p in photos],
            "slot": body.slot.value,
            "start": body.start.isoformat() if body.start else None,
            "end": body.end.isoformat() if body.end else None,
            "format": body.format,
            "seconds": body.seconds,
            "photos": len(photos),
        }
    params["blur_face"] = body.blur_face
    params["blur_background"] = body.blur_background
    params["even_colours"] = body.even_colours
    link = ShareLink(
        user_id=user.id,
        token=secrets.token_urlsafe(32),
        kind=body.kind,
        params=params,
        expires_at=_now() + timedelta(days=body.expires_days),
    )
    db.add(link)
    db.commit()
    return _out(link)


@router.get("/shares", response_model=list[ShareOut])
def list_shares(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_enabled()
    links = db.scalars(
        select(ShareLink)
        .where(
            ShareLink.user_id == user.id,
            ShareLink.revoked_at.is_(None),
            ShareLink.expires_at > _now(),
        )
        .order_by(ShareLink.created_at.desc())
    ).all()
    return [_out(link) for link in links]


@router.delete("/shares/{share_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_share(
    share_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    _require_enabled()
    link = db.scalar(
        select(ShareLink).where(ShareLink.id == share_id, ShareLink.user_id == user.id)
    )
    if link is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Share link not found")
    link.revoked_at = _now()
    db.commit()


# --- Public, no account ---


def _look(body) -> Look:
    return Look(body.blur_face, body.blur_background, body.even_colours)


def _seconds(params: dict) -> float:
    """Seconds per photo. Links made before 0.7 stored a frame rate instead."""
    return params["seconds"] if "seconds" in params else 1 / params["fps"]


def _live_link(db: Session, token: str, request: Request) -> tuple[ShareLink, User, list[Photo]]:
    _require_enabled()
    client = request.client.host if request.client else "unknown"
    if public_hits.is_limited(client):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests")
    public_hits.hit(client)
    gone = HTTPException(status.HTTP_404_NOT_FOUND, "This link has expired or was removed")
    link = db.scalar(select(ShareLink).where(ShareLink.token == token))
    if link is None or link.revoked_at is not None or link.expires_at <= _now():
        raise gone
    user = db.get(User, link.user_id)
    ids = link.params.get("photo_ids", [])
    photos = db.scalars(
        select(Photo).join(Entry).where(Photo.id.in_(ids), Entry.user_id == link.user_id)
    ).all()
    if user is None or len(photos) != len(ids):  # a covered photo was deleted
        raise gone
    by_id = {p.id: p for p in photos}
    covered = [by_id[i] for i in ids]
    # A link shows the images that were shared: replacing one of them ends it, rather than
    # publishing a photo the user never chose to share. (Links made before 0.6 have no file
    # ids and keep working.)
    file_ids = link.params.get("file_ids")
    if file_ids is not None and file_ids != [p.file_id for p in covered]:
        raise gone
    return link, user, covered


class PublicShare(BaseModel):
    kind: ShareKind
    expires_at: datetime
    media: str  # URL of the image or video
    media_type: str
    dates: list[date]


@router.get("/public/shares/{token}", response_model=PublicShare)
def public_share(token: str, request: Request, response: Response, db: Session = Depends(get_db)):
    link, _, photos = _live_link(db, token, request)
    response.headers.update(PUBLIC_HEADERS)
    fmt = link.params.get("format", "png") if link.kind == ShareKind.timelapse else "png"
    media_type = {"png": "image/png", "gif": "image/gif", "mp4": "video/mp4"}[fmt]
    return PublicShare(
        kind=link.kind,
        expires_at=link.expires_at,
        media=f"/api/public/shares/{token}/media",
        media_type=media_type,
        dates=sorted({p.entry.taken_on for p in photos}),
    )


@router.get("/public/shares/{token}/media")
def public_media(token: str, request: Request, db: Session = Depends(get_db)):
    link, user, photos = _live_link(db, token, request)
    look = Look(
        blur_face=bool(link.params.get("blur_face")),
        blur_background=bool(link.params.get("blur_background")),
        even_colours=bool(link.params.get("even_colours")),
    )
    if link.kind == ShareKind.compare:
        png = exports.cached_sheet_png(
            db, user, photos, look, salt=link.token, columns=link.params.get("columns")
        )
        return Response(png, media_type="image/png", headers=PUBLIC_HEADERS)
    _, reference = exports.timeline_of(db, user, photos[0])
    job = exports.start_timelapse(
        db, user, photos, reference, link.params["format"], _seconds(link.params), look
    )
    if job.status != "done":
        # Still rendering (first view, or the cache was cleared): the page retries.
        return Response(
            status_code=status.HTTP_202_ACCEPTED,
            headers={**PUBLIC_HEADERS, "Retry-After": "5"},
        )
    media_type = "image/gif" if job.path.suffix == ".gif" else "video/mp4"
    return FileResponse(job.path, media_type=media_type, headers=PUBLIC_HEADERS)
