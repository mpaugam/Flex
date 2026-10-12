from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import ReminderInterval, WeightUnit

USERNAME_PATTERN = r"^[A-Za-z0-9_.-]{3,32}$"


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
    has_password: bool
    created_at: datetime


class UserUpdate(BaseModel):
    weight_unit: WeightUnit | None = None
    reminder_interval: ReminderInterval | None = None
    show_bonus: bool | None = None
    height_cm: float | None = Field(default=None, gt=50, lt=272)


class SessionOut(BaseModel):
    user: UserOut
    access_token: str | None = None
    expires_at: datetime | None = None


class AuthConfig(BaseModel):
    registration_open: bool
    oidc_enabled: bool
    share_links_enabled: bool


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    is_admin: bool
    created_at: datetime


class AdminSettings(BaseModel):
    registration_open: bool
