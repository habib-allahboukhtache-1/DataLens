"""Owner authentication routes: status, setup, login, logout, password change."""

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.deps import get_auth_service, get_settings
from app.core.config import Settings
from app.core.errors import ApiError
from app.schemas.auth import (
    AuthSessionOut,
    AuthStatusOut,
    CredentialsIn,
    PasswordChangeIn,
    SetupIn,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _cookie(request: Request, settings: Settings) -> str | None:
    return request.cookies.get(settings.auth_cookie_name)


def _set_session_cookie(
    response: Response, settings: Settings, service: AuthService, token: str
) -> None:
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=token,
        max_age=service.session_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=service.cookie_secure,
        path="/",
    )


def _clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=settings.auth_cookie_name, path="/")


def _session_out(status: AuthStatusOut, service: AuthService) -> AuthSessionOut:
    return AuthSessionOut(**status.model_dump(), expires_in_seconds=service.session_ttl_seconds)


@router.get(
    "/status",
    response_model=AuthStatusOut,
    summary="Authentication state (public)",
)
def auth_status(
    request: Request,
    service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> AuthStatusOut:
    return service.status(_cookie(request, settings))


@router.post(
    "/setup",
    response_model=AuthSessionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create the owner account (only when none exists)",
)
def setup_owner(
    payload: SetupIn,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> AuthSessionOut:
    auth_status_out, token = service.setup_owner(payload)
    _set_session_cookie(response, settings, service, token)
    return _session_out(auth_status_out, service)


@router.post(
    "/register",
    response_model=AuthSessionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a member account (when registration is allowed)",
)
def register(
    payload: SetupIn,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> AuthSessionOut:
    client_key = request.client.host if request.client else "unknown"
    auth_status_out, token = service.register(payload, client_key)
    _set_session_cookie(response, settings, service, token)
    return _session_out(auth_status_out, service)


@router.post(
    "/login",
    response_model=AuthSessionOut,
    summary="Sign in with the owner credentials",
    description="Rate limited after repeated failures (429 with a retry hint).",
)
def login(
    payload: CredentialsIn,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> AuthSessionOut:
    client_key = request.client.host if request.client else "unknown"
    auth_status_out, token = service.login(payload, client_key)
    _set_session_cookie(response, settings, service, token)
    return _session_out(auth_status_out, service)


@router.post(
    "/logout",
    response_model=AuthStatusOut,
    summary="Sign out and invalidate the server-side session",
)
def logout(
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> AuthStatusOut:
    service.logout(_cookie(request, settings))
    _clear_session_cookie(response, settings)
    return service.status(None)


@router.post(
    "/password",
    response_model=AuthSessionOut,
    summary="Change the owner password (invalidates other sessions)",
)
def change_password(
    payload: PasswordChangeIn,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> AuthSessionOut:
    user = service.user_for_token(_cookie(request, settings))
    if user is None:
        raise ApiError(401, "not_authenticated", "Sign in to continue.")
    auth_status_out, token = service.change_password(
        user, payload.current_password, payload.new_password
    )
    _set_session_cookie(response, settings, service, token)
    return _session_out(auth_status_out, service)
