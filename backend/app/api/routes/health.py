"""Health-check routes: liveness plus component readiness.

The overall status only depends on required infrastructure (database and
dataset storage). Optional capabilities (GPU, LLM provider) are reported for
operators but never make the application look unhealthy.
"""

from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.deps import get_settings
from app.core.config import Settings
from app.core.database import connect as connect_database
from app.schemas.dataset import HealthCheckOut, HealthOut

router = APIRouter(tags=["health"])


def _database_check(settings: Settings) -> HealthCheckOut:
    try:
        connection = connect_database(settings.database_target, timeout=2.0)
        try:
            connection.execute("SELECT 1").fetchone()
        finally:
            connection.close()
        return HealthCheckOut(status="ok")
    except Exception as exc:  # noqa: BLE001 - any driver failure means unhealthy
        return HealthCheckOut(status="error", detail=exc.__class__.__name__)


def _storage_check(settings: Settings) -> HealthCheckOut:
    directory = Path(settings.datasets_dir)
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / ".health-probe"
        probe.write_text("ok", encoding="ascii")
        probe.unlink()
        return HealthCheckOut(status="ok")
    except OSError as exc:
        return HealthCheckOut(status="error", detail=exc.__class__.__name__)


def _gpu_check(request: Request) -> HealthCheckOut:
    service = getattr(request.app.state, "compute_service", None)
    if service is None:
        return HealthCheckOut(status="unavailable", detail="compute service not configured", required=False)
    try:
        capabilities = service.capabilities()
    except Exception:  # noqa: BLE001 - optional probe must never break health
        return HealthCheckOut(status="unavailable", detail="detection failed", required=False)
    if capabilities.gpu.available:
        names = ", ".join(capabilities.gpu_workloads) or "no GPU workloads"
        return HealthCheckOut(
            status="available",
            detail=f"{capabilities.gpu.name} ({names})",
            required=False,
        )
    return HealthCheckOut(status="unavailable", detail="no NVIDIA GPU detected", required=False)


def _assistant_check(request: Request) -> HealthCheckOut:
    service = getattr(request.app.state, "assistant_service", None)
    if service is None:
        return HealthCheckOut(status="unavailable", detail="assistant not configured", required=False)
    try:
        settings_out = service.get_settings()
    except Exception:  # noqa: BLE001 - optional probe must never break health
        return HealthCheckOut(status="unavailable", detail="configuration unreadable", required=False)
    if settings_out.configured:
        return HealthCheckOut(
            status="configured",
            detail=f"{settings_out.provider}/{settings_out.model}",
            required=False,
        )
    return HealthCheckOut(status="not_configured", detail="no LLM provider configured", required=False)


@router.get("/health", response_model=HealthOut)
def health(
    request: Request, response: Response, settings: Settings = Depends(get_settings)
) -> HealthOut:
    checks = {
        "database": _database_check(settings),
        "storage": _storage_check(settings),
        "gpu": _gpu_check(request),
        "assistant_provider": _assistant_check(request),
    }
    required_ok = all(
        check.status == "ok" for check in checks.values() if check.required
    )
    if not required_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthOut(
        status="ok" if required_ok else "degraded",
        version=settings.app_version,
        timestamp=datetime.now(UTC),
        checks=checks,
    )
