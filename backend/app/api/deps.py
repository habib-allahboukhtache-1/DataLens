"""FastAPI dependencies."""

from fastapi import Request

from app.core.config import Settings
from app.services.assistant_service import AssistantService
from app.services.auth_service import AuthService
from app.services.cleaning_service import CleaningService
from app.services.compute_service import ComputeService
from app.services.dataset_service import DatasetService
from app.services.ml_service import MLService
from app.services.profiling_service import ProfilingService


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_dataset_service(request: Request) -> DatasetService:
    return request.app.state.dataset_service


def get_profiling_service(request: Request) -> ProfilingService:
    return request.app.state.profiling_service


def get_cleaning_service(request: Request) -> CleaningService:
    return request.app.state.cleaning_service


def get_ml_service(request: Request) -> MLService:
    return request.app.state.ml_service


def get_compute_service(request: Request) -> ComputeService:
    return request.app.state.compute_service


def get_assistant_service(request: Request) -> AssistantService:
    return request.app.state.assistant_service


def get_auth_service(request: Request) -> AuthService:
    return request.app.state.auth_service
