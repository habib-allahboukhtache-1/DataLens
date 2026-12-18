"""HTTP middleware: authentication guard and request correlation ids."""

import logging
import uuid
from collections.abc import Awaitable, Callable
from contextvars import ContextVar

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.core.config import Settings
from app.core.context import reset_current_user, set_current_user
from app.services.auth_service import AuthService

logger = logging.getLogger("datalens.request")

REQUEST_ID_HEADER = "X-Request-ID"
request_id_context: ContextVar[str] = ContextVar("request_id", default="-")

PUBLIC_API_PATHS = {"/api/v1/health"}
PUBLIC_API_PREFIXES = ("/api/v1/auth/",)
PUBLIC_DOC_PATHS = {"/docs", "/openapi.json", "/redoc", "/docs/oauth2-redirect"}

_Next = Callable[[Request], Awaitable[Response]]


def install_request_id_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next: _Next) -> Response:
        incoming = request.headers.get(REQUEST_ID_HEADER, "").strip()
        request_id = incoming[:64] if incoming else uuid.uuid4().hex[:16]
        token = request_id_context.set(request_id)
        try:
            response = await call_next(request)
        finally:
            request_id_context.reset(token)
        response.headers[REQUEST_ID_HEADER] = request_id
        return response


def install_body_limit_middleware(app: FastAPI, settings: Settings) -> None:
    """Reject oversized JSON bodies before they are read into memory.

    Multipart uploads are exempt: the upload service enforces its own cap while
    streaming to disk.
    """

    @app.middleware("http")
    async def body_limit_middleware(request: Request, call_next: _Next) -> Response:
        if request.method in ("POST", "PUT", "PATCH"):
            content_type = request.headers.get("content-type", "")
            if content_type.startswith("application/json"):
                raw_length = request.headers.get("content-length")
                if raw_length:
                    try:
                        length = int(raw_length)
                    except ValueError:
                        length = 0
                    if length > settings.max_json_body_bytes:
                        return JSONResponse(
                            status_code=413,
                            content={
                                "detail": "Request body is too large.",
                                "code": "request_too_large",
                            },
                        )
        return await call_next(request)


def install_auth_middleware(
    app: FastAPI, settings: Settings, auth_service: AuthService
) -> None:
    """Require a valid owner session for every API route except the public ones.

    Also applies a same-origin check to state-changing requests carrying a
    session cookie (CSRF hardening on top of SameSite=Lax).
    """

    @app.middleware("http")
    async def auth_middleware(request: Request, call_next: _Next) -> Response:
        path = request.url.path
        if (
            not settings.auth_required
            or request.method == "OPTIONS"
            or not path.startswith("/api/")
            or path in PUBLIC_API_PATHS
            or path in PUBLIC_DOC_PATHS
            or path.startswith(PUBLIC_API_PREFIXES)
        ):
            return await call_next(request)
        token = request.cookies.get(settings.auth_cookie_name)
        user = auth_service.user_for_token(token)
        if user is None:
            return JSONResponse(
                status_code=401,
                content={"detail": "Sign in to continue.", "code": "not_authenticated"},
            )
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin and origin not in settings.cors_origin_list:
                logger.warning("Rejected cross-origin %s %s from %s", request.method, path, origin)
                return JSONResponse(
                    status_code=403,
                    content={
                        "detail": "Cross-origin request rejected.",
                        "code": "csrf_origin_mismatch",
                    },
                )
        request.state.user = user
        token = set_current_user(user)
        try:
            return await call_next(request)
        finally:
            reset_current_user(token)
