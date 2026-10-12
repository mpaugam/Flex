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
)
from app.security import get_secret_key


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Flex",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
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
    app.include_router(auth.router)
    app.include_router(admin.router)
    app.include_router(entries.router)
    app.include_router(photos.router)
    app.include_router(alignment.router)
    app.include_router(imports.router)
    app.include_router(export.router)
    app.include_router(reminders.router)
    return app


app = create_app()
