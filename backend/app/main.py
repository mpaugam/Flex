import logging
import shutil
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app import __version__
from app.config import get_settings
from app.routers import (
    admin,
    alignment,
    auth,
    entries,
    export,
    health,
    imports,
    photos,
    reminders,
    shares,
    tokens,
    trends,
)
from app.security import get_secret_key
from app.session_refresh import SessionRefreshMiddleware


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Refit cached alignments when the rules changed. Fits only (no detection): about
    # 10 ms per photo, so a few seconds for a large history, before serving.
    from app.alignment_service import refresh_if_rules_changed

    try:
        refresh_if_rules_changed()
    except Exception:
        logging.getLogger(__name__).exception("Refitting after a rules change failed")
    from app import backup, notify

    # Export ZIPs of downloads cut short (their clean-up only runs after a full download).
    shutil.rmtree(get_settings().data_dir / "tmp", ignore_errors=True)
    backup.start()
    notify.start()
    yield
    notify.stop()
    backup.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        lifespan=lifespan,
        title="Flex",
        version=__version__,
        # FastAPI's docs page loads Swagger UI from a CDN: no third-party calls, so only the
        # schema is served (open it in any OpenAPI viewer).
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.add_middleware(SessionRefreshMiddleware)
    if settings.oidc_enabled:
        # Only holds the OIDC state and nonce during the login redirect.
        app.add_middleware(
            SessionMiddleware,
            secret_key=get_secret_key(),
            session_cookie="flex_oidc",
            max_age=600,
            same_site="lax",
            https_only=settings.cookie_secure,
        )
    app.include_router(health.router)
    app.include_router(tokens.router)
    app.include_router(auth.router)
    app.include_router(admin.router)
    app.include_router(entries.router)
    app.include_router(photos.router)
    app.include_router(alignment.router)
    app.include_router(imports.router)
    app.include_router(export.router)
    app.include_router(reminders.router)
    app.include_router(shares.router)
    app.include_router(trends.router)
    return app


app = create_app()
