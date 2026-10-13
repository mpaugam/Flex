"""Instance configuration, read from environment variables (see .env.example)."""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = Path("/data")
    # Pose model files (downloaded at image build time, see backend/scripts/fetch_models.py).
    models_dir: Path = Path(__file__).resolve().parents[1] / "models"
    secret_key: str | None = None

    allow_registration: bool = True
    cookie_secure: bool = False
    session_days: int = 30
    max_upload_mb: int = 25
    # Archive import (ZIP of photos to sort): size of the archive and number of photos.
    max_import_mb: int = 2048
    max_import_files: int = 1000
    share_links_enabled: bool = False
    # Daily database snapshots kept in DATA_DIR/backups (0 turns them off).
    backup_keep: int = 7

    # Public base URL (for example https://flex.example.org). Only needed for OIDC redirects.
    public_url: str | None = None
    oidc_issuer: str | None = None
    oidc_client_id: str | None = None
    oidc_client_secret: str | None = None
    oidc_scopes: str = "openid profile"

    @field_validator("public_url", "oidc_issuer", "oidc_client_id", "oidc_client_secret")
    @classmethod
    def empty_is_none(cls, value: str | None) -> str | None:
        return value or None

    @property
    def database_url(self) -> str:
        return f"sqlite:///{(self.data_dir / 'flex.db').as_posix()}"

    @property
    def photos_dir(self) -> Path:
        return self.data_dir / "photos"

    @property
    def imports_dir(self) -> Path:
        return self.data_dir / "imports"

    @property
    def oidc_enabled(self) -> bool:
        return bool(self.oidc_issuer and self.oidc_client_id and self.oidc_client_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()
