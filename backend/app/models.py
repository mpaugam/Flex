"""Database models. See docs/SPEC.md, section "Data model"."""

import enum
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _enum(cls: type[enum.Enum]) -> Enum:
    # Stored as plain strings: no native enum types in SQLite, and adding a value
    # later does not need a table rebuild.
    return Enum(
        cls,
        native_enum=False,
        create_constraint=False,
        length=16,
        values_callable=lambda e: [m.value for m in e],
    )


class WeightUnit(enum.StrEnum):
    kg = "kg"
    lb = "lb"


class ReminderInterval(enum.StrEnum):
    weekly = "weekly"
    biweekly = "biweekly"
    monthly = "monthly"
    off = "off"


class Slot(enum.StrEnum):
    front = "front"
    back = "back"
    side = "side"
    bonus = "bonus"


class AlignStatus(enum.StrEnum):
    pending = "pending"
    good = "good"
    review = "review"
    poor = "poor"
    manual = "manual"


class ShareKind(enum.StrEnum):
    compare = "compare"
    timelapse = "timelapse"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    oidc_sub: Mapped[str | None] = mapped_column(String(255), unique=True)
    # Optional, only used to send password reset links. Stored lower case.
    email: Mapped[str | None] = mapped_column(String(254), unique=True, index=True)
    # Photo session reminders by email too (needs an email and SMTP), sent once per due
    # period: reminder_emailed_on is the day of the last one.
    email_reminders: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    reminder_emailed_on: Mapped[date | None] = mapped_column(Date)
    weight_unit: Mapped[WeightUnit] = mapped_column(_enum(WeightUnit), default=WeightUnit.kg)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    reminder_interval: Mapped[ReminderInterval] = mapped_column(
        _enum(ReminderInterval), default=ReminderInterval.monthly
    )
    show_bonus: Mapped[bool] = mapped_column(Boolean, default=True)
    height_cm: Mapped[float | None] = mapped_column(Float)
    # Bumped on password change or "log out everywhere": every older JWT stops working.
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    entries: Mapped[list["Entry"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    share_links: Mapped[list["ShareLink"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    access_tokens: Mapped[list["AccessToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class Entry(Base):
    __tablename__ = "entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    taken_on: Mapped[date] = mapped_column(Date, index=True)
    weight_kg: Mapped[float | None] = mapped_column(Float)
    body_fat_pct: Mapped[float | None] = mapped_column(Float)
    note: Mapped[str | None] = mapped_column(Text)
    # Tape measurements, always stored in centimetres.
    waist_cm: Mapped[float | None] = mapped_column(Float)
    chest_cm: Mapped[float | None] = mapped_column(Float)
    neck_cm: Mapped[float | None] = mapped_column(Float)
    shoulders_cm: Mapped[float | None] = mapped_column(Float)
    hips_cm: Mapped[float | None] = mapped_column(Float)
    abdomen_cm: Mapped[float | None] = mapped_column(Float)  # at the navel
    # arm_cm and thigh_cm predate left and right: "side not specified", never guessed.
    arm_cm: Mapped[float | None] = mapped_column(Float)
    arm_left_cm: Mapped[float | None] = mapped_column(Float)
    arm_right_cm: Mapped[float | None] = mapped_column(Float)
    forearm_left_cm: Mapped[float | None] = mapped_column(Float)
    forearm_right_cm: Mapped[float | None] = mapped_column(Float)
    thigh_cm: Mapped[float | None] = mapped_column(Float)
    thigh_left_cm: Mapped[float | None] = mapped_column(Float)
    thigh_right_cm: Mapped[float | None] = mapped_column(Float)
    calf_left_cm: Mapped[float | None] = mapped_column(Float)
    calf_right_cm: Mapped[float | None] = mapped_column(Float)
    # Skinfolds, in millimetres.
    skinfold_abdominal_mm: Mapped[float | None] = mapped_column(Float)
    skinfold_suprailiac_mm: Mapped[float | None] = mapped_column(Float)
    skinfold_thigh_mm: Mapped[float | None] = mapped_column(Float)
    # When they were taken: morning_fasted, post_workout or other.
    conditions: Mapped[str | None] = mapped_column(String(16))
    # A training phase that starts with this entry and lasts until the next entry that
    # starts one (bulk, cut, maintain, recovery).
    phase: Mapped[str | None] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user: Mapped[User] = relationship(back_populates="entries")
    photos: Mapped[list["Photo"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan", passive_deletes=True
    )


class Photo(Base):
    __tablename__ = "photos"
    __table_args__ = (UniqueConstraint("entry_id", "slot"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("entries.id", ondelete="CASCADE"), index=True)
    slot: Mapped[Slot] = mapped_column(_enum(Slot))
    bonus_label: Mapped[str | None] = mapped_column(String(64))
    file_id: Mapped[str] = mapped_column(String(36), unique=True)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    exif_taken_at: Mapped[datetime | None] = mapped_column(DateTime)

    # {"model": str, "points": {name: [x, y, score]}, "edited": [names]}, normalized coordinates.
    landmarks: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    facing: Mapped[str | None] = mapped_column(String(8))
    flip: Mapped[bool] = mapped_column(Boolean, default=False)

    align_residual: Mapped[float | None] = mapped_column(Float)
    align_status: Mapped[AlignStatus] = mapped_column(
        _enum(AlignStatus), default=AlignStatus.pending
    )
    # Cache of the last fit against the slot reference, refreshed by realign_slot() whenever
    # the slot changes (never edited directly). align_matrix maps this photo's canonical frame
    # to the reference's, mirror included; the manual adjustment is applied on top of it.
    align_matrix: Mapped[list[float] | None] = mapped_column(JSON)
    align_reason: Mapped[str | None] = mapped_column(String(64))
    align_stretch: Mapped[float | None] = mapped_column(Float)
    # Consistency hints: "camera" (setup changed since the previous entry), "jump" (moves
    # more than both neighbours once aligned).
    align_flags: Mapped[list[str] | None] = mapped_column(JSON)
    # Median RGB of the background (app.colour), for evening out white balance and exposure.
    colour_stats: Mapped[list[float] | None] = mapped_column(JSON)

    # Manual adjustment, a similarity about the stage center composed after the auto transform.
    # Only applied while adj_reference_id is the current reference of the slot.
    adj_dx: Mapped[float] = mapped_column(Float, default=0.0)
    adj_dy: Mapped[float] = mapped_column(Float, default=0.0)
    adj_scale: Mapped[float] = mapped_column(Float, default=1.0)
    adj_rot: Mapped[float] = mapped_column(Float, default=0.0)
    adj_reference_id: Mapped[int | None] = mapped_column(
        ForeignKey("photos.id", ondelete="SET NULL")
    )

    is_reference: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    entry: Mapped[Entry] = relationship(back_populates="photos")


class ImportStatus(enum.StrEnum):
    pending = "pending"  # extracted from the archive, not processed yet
    ready = "ready"  # processed (variants stored, detection done), waiting to be sorted
    failed = "failed"  # not a readable image


class ImportItem(Base):
    """A photo from an uploaded archive, waiting for the user to sort it into a slot (the app
    never guesses the slot). Committing moves its files to a Photo (same file_id, no copy);
    discarding deletes them."""

    __tablename__ = "import_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    batch: Mapped[str] = mapped_column(String(36), index=True)
    position: Mapped[int] = mapped_column(Integer)  # order inside the archive
    original_name: Mapped[str] = mapped_column(String(255))
    status: Mapped[ImportStatus] = mapped_column(_enum(ImportStatus), default=ImportStatus.pending)
    error: Mapped[str | None] = mapped_column(String(255))
    file_id: Mapped[str | None] = mapped_column(String(36), unique=True)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    exif_taken_at: Mapped[datetime | None] = mapped_column(DateTime)
    landmarks: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ShareLink(Base):
    __tablename__ = "share_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[ShareKind] = mapped_column(_enum(ShareKind))
    params: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime)

    user: Mapped[User] = relationship(back_populates="share_links")


class AppSetting(Base):
    """Instance-wide settings editable by the admin (for example registration_open)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)


class AccessToken(Base):
    """A personal access token for scripts and assistants (see app/access_tokens.py). Only a
    SHA-256 of the token is stored; revoking one deletes its row."""

    __tablename__ = "access_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    # The first characters of the token, shown in the list so the user can tell them apart.
    prefix: Mapped[str] = mapped_column(String(16))
    # Space-separated scopes: "read", "measurements:write".
    scopes: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime)

    user: Mapped[User] = relationship(back_populates="access_tokens")
