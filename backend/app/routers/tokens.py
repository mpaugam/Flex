"""Personal access tokens: the signed-in user creates, lists and revokes them. These endpoints
need a real session (get_current_user refuses access tokens), so a token cannot make others."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.access_tokens import MAX_PER_USER, SCOPES, new_token, parse_scopes
from app.db import get_db
from app.deps import get_current_user
from app.models import AccessToken, User, utcnow
from app.schemas import AccessTokenCreated, AccessTokenIn, AccessTokenOut

router = APIRouter(prefix="/api/auth/tokens", tags=["auth"])


def token_out(row: AccessToken) -> AccessTokenOut:
    return AccessTokenOut(
        id=row.id,
        name=row.name,
        prefix=row.prefix,
        scopes=[s for s in SCOPES if s in parse_scopes(row.scopes)],
        created_at=row.created_at,
        expires_at=row.expires_at,
        last_used_at=row.last_used_at,
    )


@router.get("", response_model=list[AccessTokenOut])
def list_tokens(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(AccessToken).where(AccessToken.user_id == user.id).order_by(AccessToken.id)
    ).all()
    return [token_out(r) for r in rows]


@router.post("", response_model=AccessTokenCreated, status_code=status.HTTP_201_CREATED)
def create_token(
    body: AccessTokenIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    count = db.scalar(
        select(func.count()).select_from(AccessToken).where(AccessToken.user_id == user.id)
    )
    if count >= MAX_PER_USER:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"At most {MAX_PER_USER} tokens: revoke one first"
        )
    token, token_hash, prefix = new_token()
    now = utcnow()
    row = AccessToken(
        user_id=user.id,
        name=body.name,
        token_hash=token_hash,
        prefix=prefix,
        scopes=" ".join(s for s in SCOPES if s in body.scopes),
        created_at=now,
        expires_at=now + timedelta(days=body.expires_in_days) if body.expires_in_days else None,
    )
    db.add(row)
    db.commit()
    return AccessTokenCreated(**token_out(row).model_dump(), token=token)


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_token(
    token_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    row = db.scalar(
        select(AccessToken).where(AccessToken.id == token_id, AccessToken.user_id == user.id)
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Token not found")
    db.delete(row)
    db.commit()
