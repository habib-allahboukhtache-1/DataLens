"""FastAPI dependencies."""

from fastapi import Request

from app.core.config import Settings
from app.services.dataset_service import DatasetService
from app.services.profiling_service import ProfilingService


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_dataset_service(request: Request) -> DatasetService:
    return request.app.state.dataset_service


def get_profiling_service(request: Request) -> ProfilingService:
    return request.app.state.profiling_service
