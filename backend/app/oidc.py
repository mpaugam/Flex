from functools import lru_cache

from authlib.integrations.starlette_client import OAuth

from app.config import get_settings


@lru_cache
def get_oauth() -> OAuth | None:
    settings = get_settings()
    if not settings.oidc_enabled:
        return None
    oauth = OAuth()
    oauth.register(
        "oidc",
        server_metadata_url=settings.oidc_issuer.rstrip("/") + "/.well-known/openid-configuration",
        client_id=settings.oidc_client_id,
        client_secret=settings.oidc_client_secret,
        client_kwargs={"scope": settings.oidc_scopes, "code_challenge_method": "S256"},
    )
    return oauth
