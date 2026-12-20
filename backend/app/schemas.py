import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import AlignStatus, ReminderInterval, Slot, WeightUnit

USERNAME_PATTERN = r"^[A-Za-z0-9_.-]{3,32}$"
# Deliberately loose: one @, a dot in the domain, no spaces. The mail server has the last word.
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class Credentials(BaseModel):
    username: str = Field(pattern=USERNAME_PATTERN)
    password: str = Field(min_length=8, max_length=256)

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        return value.lower()


class LoginRequest(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)
    # Native clients ask for the JWT in the body and send it as a Bearer token.
    return_token: bool = False


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(min_length=8, max_length=256)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    is_admin: bool
    weight_unit: WeightUnit
    reminder_interval: ReminderInterval
    show_bonus: bool
    height_cm: float | None
    email: str | None
    email_reminders: bool
    has_password: bool
    created_at: datetime


class UserUpdate(BaseModel):
    weight_unit: WeightUnit | None = None
    reminder_interval: ReminderInterval | None = None
    show_bonus: bool | None = None
    height_cm: float | None = Field(default=None, gt=50, lt=272)
    # "" removes it.
    email: str | None = Field(default=None, max_length=254)
    email_reminders: bool | None = None

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().lower()
        if value and not EMAIL_PATTERN.fullmatch(value):
            raise ValueError("Not an email address")
        return value


class SessionOut(BaseModel):
    user: UserOut
    access_token: str | None = None
    expires_at: datetime | None = None


class AuthConfig(BaseModel):
    registration_open: bool
    oidc_enabled: bool
    share_links_enabled: bool
    # Password reset links can be sent by email (SMTP configured).
    password_reset_email: bool = False


class ForgotPassword(BaseModel):
    login: str = Field(max_length=254)  # username or email


class PasswordReset(BaseModel):
    token: str = Field(max_length=2048)
    new_password: str = Field(min_length=8, max_length=256)


class AccountDeletion(BaseModel):
    # Accounts with a password confirm with it, single sign-on accounts with their username.
    password: str | None = Field(default=None, max_length=256)
    username: str | None = Field(default=None, max_length=64)


class ResetLinkOut(BaseModel):
    path: str  # relative to the app's address: /reset#token=...
    expires_at: datetime


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    is_admin: bool
    created_at: datetime


class AdminSettings(BaseModel):
    registration_open: bool


# --- Personal access tokens ---

TokenScope = Literal["read", "measurements:write"]


class AccessTokenIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    scopes: list[TokenScope] = Field(min_length=1)
    # None: the token lives until it is revoked.
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name cannot be blank")
        return value


class AccessTokenOut(BaseModel):
    id: int
    name: str
    prefix: str
    scopes: list[TokenScope]
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None


class AccessTokenCreated(AccessTokenOut):
    """Returned once, at creation: the only time the token itself is sent."""

    token: str


# --- Entries and photos ---

LB_PER_KG = 2.20462262185
BONUS_LABEL_MAX = 64
NOTE_MAX = 2000


def to_kg(weight: float | None, unit: WeightUnit) -> float | None:
    if weight is None:
        return None
    return weight / LB_PER_KG if unit == WeightUnit.lb else weight


def clean_bonus_label(label: str | None) -> str | None:
    label = " ".join((label or "").split())
    return label[:BONUS_LABEL_MAX] or None


class PhotoUrls(BaseModel):
    thumb: str
    display: str
    full: str
    # Person mask for the background blur, once computed (None before, or without the model).
    mask: str | None = None


class PhotoOut(BaseModel):
    id: int
    slot: Slot
    bonus_label: str | None
    width: int
    height: int
    aspect: float
    exif_taken_at: datetime | None
    align_status: AlignStatus
    is_reference: bool
    urls: PhotoUrls


MEASUREMENTS = ("waist_cm", "chest_cm", "arm_cm", "thigh_cm")
Phase = Literal["bulk", "cut", "maintain", "recovery"]
PHASES = ("bulk", "cut", "maintain", "recovery")


class EntryOut(BaseModel):
    id: int
    taken_on: date
    weight_kg: float | None
    body_fat_pct: float | None
    note: str | None
    waist_cm: float | None = None
    chest_cm: float | None = None
    arm_cm: float | None = None
    thigh_cm: float | None = None
    phase: Phase | None = None
    photos: list[PhotoOut]


class EntryUpdate(BaseModel):
    taken_on: date | None = None
    weight: float | None = Field(default=None, gt=0, lt=1500)
    unit: WeightUnit | None = None
    body_fat_pct: float | None = Field(default=None, ge=1, le=75)
    note: str | None = Field(default=None, max_length=NOTE_MAX)
    # Centimetres (the app converts from inches). null clears.
    waist_cm: float | None = Field(default=None, gt=10, lt=400)
    chest_cm: float | None = Field(default=None, gt=10, lt=400)
    arm_cm: float | None = Field(default=None, gt=5, lt=200)
    thigh_cm: float | None = Field(default=None, gt=5, lt=300)
    phase: Phase | None = None


class ExifOut(BaseModel):
    taken_at: datetime | None
    taken_on: date | None


# --- Timeline and alignment ---


class AdjustIn(BaseModel):
    """Manual adjustment, in stage units (fractions of the stage height) and degrees."""

    dx: float = Field(0.0, ge=-1, le=1)
    dy: float = Field(0.0, ge=-1, le=1)
    scale: float = Field(1.0, ge=0.5, le=2)
    rot: float = Field(0.0, ge=-45, le=45)


class FramingHint(BaseModel):
    code: str
    value: float | None = None


class TimelineItem(BaseModel):
    entry_id: int
    photo_id: int
    taken_on: date
    weight_kg: float | None
    body_fat_pct: float | None
    aspect: float
    # SVG matrix(a, b, c, d, e, f): photo canonical frame -> reference canonical frame.
    matrix: list[float]
    align_status: AlignStatus
    align_residual: float | None
    align_reason: str | None
    flags: list[str]
    mirrored: bool
    is_reference: bool
    adjust: AdjustIn | None
    # How this photo was shot compared with the reference (empty for the reference).
    framing: list[FramingHint] = []
    # Per-channel gains that match this photo's background colour to the common target (the
    # front reference's), so every slot and session is evened to the same colour.
    colour_gain: list[float] | None = None
    urls: PhotoUrls


class TimelineOut(BaseModel):
    slot: Slot
    label: str | None
    ref_aspect: float
    reference_id: int | None
    reference_is_chosen: bool
    suggested_reference_id: int | None
    # Horizontal guide lines from the reference (canonical y): head, shoulders, hips, knees, feet.
    guides: dict[str, float]
    # Display frame [x, y, width, height] in the reference frame: same aspect for every slot.
    frame: list[float]
    items: list[TimelineItem]


class TimelineSlot(BaseModel):
    slot: Slot
    label: str | None
    count: int


class LandmarksIn(BaseModel):
    """User-corrected joints, normalized coordinates in [0, 1]."""

    points: dict[str, tuple[float, float]] = Field(min_length=1)


class ReviewItem(BaseModel):
    photo_id: int
    entry_id: int
    taken_on: date
    slot: Slot
    label: str | None
    align_status: AlignStatus
    align_residual: float | None
    align_reason: str | None
    flags: list[str]
    thumb: str


class PhotoReference(BaseModel):
    photo_id: int
    taken_on: date
    aspect: float
    urls: PhotoUrls


class PhotoAlignment(BaseModel):
    """Everything the adjust dialog needs for one photo."""

    photo_id: int
    entry_id: int
    taken_on: date
    slot: Slot
    label: str | None
    aspect: float
    urls: PhotoUrls
    # Normalized [x, y, score] per keypoint, and the names corrected by hand.
    landmarks: dict[str, list[float]] | None
    edited: list[str]
    auto_matrix: list[float]  # SVG order, without the manual adjustment
    adjust: AdjustIn | None
    previous_adjust: AdjustIn | None  # the previous entry's, for "copy from previous"
    align_status: AlignStatus
    align_residual: float | None
    align_reason: str | None
    flags: list[str]
    is_reference: bool
    reference: PhotoReference | None
    guides: dict[str, float]


# --- Archive import ---


class ImportItemOut(BaseModel):
    id: int
    name: str  # file name inside the archive, without folders
    status: str  # pending, ready or failed
    error: str | None
    aspect: float | None
    taken_on: date | None  # EXIF capture date
    urls: PhotoUrls | None


class ImportBatchOut(BaseModel):
    batch: str
    done: bool  # nothing left to process
    items: list[ImportItemOut]


class ImportBatchSummary(BaseModel):
    batch: str
    created_at: datetime
    total: int
    ready: int


class ImportAssignmentIn(BaseModel):
    id: int
    slot: Slot | None  # None: skip this photo
    taken_on: date | None = None  # overrides the EXIF date
    bonus_label: str | None = Field(default=None, max_length=BONUS_LABEL_MAX)


class ImportCommitIn(BaseModel):
    assignments: list[ImportAssignmentIn]


class ImportConflict(BaseModel):
    id: int
    name: str
    reason: str


class ImportCommitOut(BaseModel):
    created_entries: int
    updated_entries: int
    photos: int
    skipped: int
    conflicts: list[ImportConflict]
