"""Top-level API router (versioned under /api/v1)."""

from fastapi import APIRouter

from app.api.routes import (
    assistant,
    auth,
    cleaning,
    compute,
    datasets,
    health,
    ml,
    profiling,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(datasets.router)
api_router.include_router(profiling.router)
api_router.include_router(cleaning.router)
api_router.include_router(ml.router)
api_router.include_router(compute.router)
api_router.include_router(assistant.router)
