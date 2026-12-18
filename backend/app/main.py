"""FastAPI application entry point.

Run locally with::

    uvicorn app.main:app --reload --port 8000
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.middleware import (
    install_auth_middleware,
    install_body_limit_middleware,
    install_request_id_middleware,
)
from app.api.router import api_router
from app.core.config import Settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.engines.assistant import ContextBuilder, build_tool_registry
from app.engines.assistant.context import DatasetContextBuilder, ExperimentContextBuilder
from app.engines.cleaning import PolarsCleaningEngine
from app.engines.ml import MLExperimentEngine
from app.engines.polars_engine import PolarsPreviewEngine
from app.engines.profiling import PolarsDatasetProfiler
from app.repositories.assistant_repository import AssistantRepository
from app.repositories.auth_repository import AuthRepository
from app.repositories.compute_repository import ComputeRepository
from app.repositories.dataset_repository import DatasetRepository
from app.repositories.ml_repository import MLRepository
from app.services.assistant_secrets import AssistantSecretStore
from app.services.assistant_service import AssistantService
from app.services.auth_service import AuthService
from app.services.cleaning_service import CleaningService
from app.services.compute_service import ComputeService
from app.services.dataset_cache import DatasetFrameCache
from app.services.dataset_service import DatasetService
from app.services.ml_artifacts import MLArtifactStore
from app.services.ml_service import MLService
from app.services.profiling_service import ProfilingService
from app.services.storage import DatasetStorage


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging(debug=settings.debug)

    repository = DatasetRepository(settings.database_target)
    repository.init()
    storage = DatasetStorage(settings.datasets_dir)
    preview_engine = PolarsPreviewEngine()
    frame_cache = DatasetFrameCache(
        settings.dataset_cache_dir, enabled=settings.dataset_cache_enabled
    )
    # Drop cache entries whose source dataset is gone.
    frame_cache.prune({Path(record.stored_filename).stem for record in repository.list_all()})
    compute_repository = ComputeRepository(settings.database_target)
    compute_repository.init()
    compute_service = ComputeService(settings=settings, repository=compute_repository)
    dataset_service = DatasetService(
        settings=settings,
        repository=repository,
        storage=storage,
        engine=preview_engine,
    )
    profiling_service = ProfilingService(
        settings=settings,
        repository=repository,
        storage=storage,
        profiler=PolarsDatasetProfiler(frame_cache=frame_cache),
        compute_service=compute_service,
    )
    cleaning_service = CleaningService(
        settings=settings,
        repository=repository,
        storage=storage,
        engine=PolarsCleaningEngine(),
        preview_engine=preview_engine,
        frame_cache=frame_cache,
    )
    ml_repository = MLRepository(settings.database_target)
    ml_repository.init()
    ml_artifacts = MLArtifactStore(settings.ml_artifacts_dir)
    ml_service = MLService(
        settings=settings,
        dataset_repository=repository,
        ml_repository=ml_repository,
        storage=storage,
        artifacts=ml_artifacts,
        engine=MLExperimentEngine(settings),
        compute_service=compute_service,
        frame_cache=frame_cache,
    )
    auth_repository = AuthRepository(settings.database_target)
    auth_repository.init()
    auth_service = AuthService(settings=settings, repository=auth_repository)
    assistant_repository = AssistantRepository(settings.database_target)
    assistant_repository.init()
    assistant_service = AssistantService(
        settings=settings,
        repository=assistant_repository,
        secrets=AssistantSecretStore(settings.assistant_secrets_path),
        registry=build_tool_registry(),
        context_builder=ContextBuilder(
            DatasetContextBuilder(dataset_service),
            ExperimentContextBuilder(ml_service),
            max_chars=settings.assistant_context_max_chars,
        ),
        dataset_service=dataset_service,
        profiling_service=profiling_service,
        cleaning_service=cleaning_service,
        ml_service=ml_service,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.dataset_repository = repository
    app.state.dataset_service = dataset_service
    app.state.profiling_service = profiling_service
    app.state.cleaning_service = cleaning_service
    app.state.ml_service = ml_service
    app.state.compute_service = compute_service
    app.state.assistant_service = assistant_service
    app.state.auth_service = auth_service

    # Middleware order: CORS must stay outermost so preflight and error
    # responses keep their CORS headers.
    install_auth_middleware(app, settings, auth_service)
    install_body_limit_middleware(app, settings)
    install_request_id_middleware(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_host_list)
    register_error_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
