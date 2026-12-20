from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app import alignment_service, config, db, oidc, security, segmentation
from app.main import create_app
from app.ratelimit import (
    access_token_failures,
    access_token_requests,
    login_failures,
    reset_requests,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _clear_caches() -> None:
    for cached in (
        config.get_settings,
        db.get_engine,
        db.get_sessionmaker,
        security.get_secret_key,
        oidc.get_oauth,
        alignment_service.get_detector,
        segmentation.get_segmenter,
    ):
        # A test may have replaced one of them with a plain function.
        getattr(cached, "cache_clear", lambda: None)()


def run_migrations(revision: str = "head") -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    command.upgrade(cfg, revision)


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.chdir(tmp_path)  # so a developer's backend/.env is not picked up
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    # No pose model in tests unless a test injects a fake detector.
    monkeypatch.setenv("MODELS_DIR", str(tmp_path / "no-models"))
    for name in (
        "SECRET_KEY",
        "ALLOW_REGISTRATION",
        "OIDC_ISSUER",
        "SHARE_LINKS_ENABLED",
        "SMTP_HOST",
        "PUBLIC_URL",
    ):
        monkeypatch.delenv(name, raising=False)
    _clear_caches()
    for limiter in (login_failures, reset_requests, access_token_failures, access_token_requests):
        limiter.reset()
    yield tmp_path / "data"
    db.get_engine().dispose()
    _clear_caches()


@pytest.fixture
def client(data_dir: Path) -> Iterator[TestClient]:
    run_migrations()
    with TestClient(create_app()) as test_client:
        yield test_client


def register(client: TestClient, username: str = "alice", password: str = "correct horse"):
    return client.post("/api/auth/register", json={"username": username, "password": password})
