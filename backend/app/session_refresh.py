"""Sliding sessions: a successful authenticated request whose token has used up half its
lifetime gets a fresh one. The web app receives it as a new cookie, native clients (Bearer
tokens) in the X-Flex-Token header, with its expiry in X-Flex-Token-Expires."""

from http.cookies import SimpleCookie

from starlette.datastructures import MutableHeaders
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.access_tokens import is_access_token
from app.security import COOKIE_NAME, refreshed_token

TOKEN_HEADER = "X-Flex-Token"  # noqa: S105 (a header name)
EXPIRES_HEADER = "X-Flex-Token-Expires"


def _request_token(scope: Scope) -> tuple[str | None, bool]:
    """(token, is_bearer)."""
    cookie_token = None
    for name, value in scope.get("headers", []):
        if name == b"authorization":
            scheme, _, token = value.decode("latin-1").partition(" ")
            if scheme.lower() == "bearer" and token.strip():
                return token.strip(), True
        elif name == b"cookie":
            jar = SimpleCookie()
            jar.load(value.decode("latin-1"))
            if COOKIE_NAME in jar:
                cookie_token = jar[COOKIE_NAME].value
    return cookie_token, False


class SessionRefreshMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return
        token, bearer = _request_token(scope)
        # Personal access tokens do not slide: they live until revoked or expired.
        if not token or is_access_token(token):
            await self.app(scope, receive, send)
            return

        async def send_with_refresh(message: Message) -> None:
            if message["type"] == "http.response.start" and message["status"] < 400:
                headers = MutableHeaders(scope=message)
                # The endpoint set or cleared the session itself (login, logout, password).
                sets_session = any(
                    v.startswith(f"{COOKIE_NAME}=") for v in headers.getlist("set-cookie")
                )
                fresh = None if sets_session else refreshed_token(token)
                if fresh:
                    new_token, expires = fresh
                    if bearer:
                        headers[TOKEN_HEADER] = new_token
                        headers[EXPIRES_HEADER] = expires.isoformat()
                    else:
                        from app.routers.auth import set_session_cookie

                        cookie = Response()
                        set_session_cookie(cookie, new_token)
                        headers.append("set-cookie", cookie.headers["set-cookie"])
            await send(message)

        await self.app(scope, receive, send_with_refresh)
