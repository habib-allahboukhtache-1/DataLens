"""Application settings.

All configuration comes from environment variables (or a local ``.env`` file).
Paths are derived from the backend directory by default and can be overridden
in tests / deployments via ``DATA_DIR`` and ``DATABASE_PATH``.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "DataLens API"
    app_version: str = "0.1.0"
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = 8000

    # Comma-separated list of allowed CORS origins for local development.
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Authentication (single-user owner account). AUTH_REQUIRED=false is an
    # explicit local-development escape hatch; production must keep it true.
    auth_required: bool = True
    auth_cookie_name: str = "dw_session"
    auth_cookie_secure: bool | None = None  # None -> secure unless DEBUG
    auth_session_ttl_hours: int = 168
    auth_max_login_attempts: int = 5
    auth_login_window_seconds: float = 900.0
    # Open member registration after the first (admin) account exists.
    allow_registration: bool = True

    # Data locations (relative values are resolved against BACKEND_DIR).
    data_dir: Path = BACKEND_DIR / "data"
    database_path: Path = BACKEND_DIR / "data" / "workbench.db"
    # Optional PostgreSQL URL (takes precedence over database_path).
    # e.g. postgresql://user:password@host:5432/datalens
    database_url: str | None = None
    datasets_dir: Path = BACKEND_DIR / "storage" / "datasets"

    # Upload limits.
    max_upload_bytes: int = 50 * 1024 * 1024  # 50 MiB
    allowed_extensions: tuple[str, ...] = (".csv",)

    # Internal Parquet read cache for repeated full-dataset parses.
    dataset_cache_enabled: bool = True
    dataset_cache_dir: Path = BACKEND_DIR / "storage" / "cache"

    # Preview pagination hard cap (rows returned per request).
    max_preview_limit: int = 500

    # Profiling limits and caches.
    max_histogram_bins: int = 100
    max_distribution_categories: int = 50
    profile_cache_size: int = 8
    distribution_cache_size: int = 64

    # Cleaning studio limits.
    cleaning_preview_default_limit: int = 20
    cleaning_preview_max_limit: int = 100
    cleaning_max_operations: int = 200

    # Compute acceleration. CPU is always available; GPU backends are optional.
    # compute_backend: "auto" (use GPU only when supported), "cpu" or "gpu".
    compute_backend: str = "auto"
    compute_fallback_to_cpu: bool = True
    # Automatic mode stays on CPU below this row count (transfer overhead).
    gpu_min_rows: int = 20_000

    # AI Assistant. The API key never lives in Settings; it is read from
    # ASSISTANT_API_KEY or the git-ignored secrets file below.
    assistant_enabled: bool = True
    assistant_default_provider: str = "ollama"
    assistant_default_model: str = ""
    assistant_default_base_url: str | None = None
    assistant_timeout_seconds: float = 60.0
    assistant_max_tool_steps: int = 4
    assistant_max_message_chars: int = 8000
    assistant_context_max_chars: int = 12000
    assistant_history_limit: int = 20
    assistant_secrets_path: Path = BACKEND_DIR / "data" / "assistant_secrets.json"
    # Allow loopback/private provider URLs (needed for a local Ollama server).
    assistant_allow_private_provider_urls: bool = True
    # Reject JSON request bodies above this size (uploads have their own cap).
    max_json_body_bytes: int = 2 * 1024 * 1024
    # Comma-separated Host header allow-list ("*" in development).
    trusted_hosts: str = "*"

    # ML Laboratory limits (CPU only).
    ml_artifacts_dir: Path = BACKEND_DIR / "storage" / "ml_artifacts"
    ml_max_feature_columns: int = 200
    ml_max_rows: int = 100_000
    ml_min_rows: int = 10
    ml_max_missing_target_fraction: float = 0.25
    ml_min_test_size: float = 0.1
    ml_max_test_size: float = 0.5
    ml_max_models_per_experiment: int = 6
    ml_max_estimators: int = 300
    ml_max_neighbors: int = 50
    # Parallel workers for scikit-learn estimators (-1 = all logical cores).
    ml_n_jobs: int = -1
    ml_max_training_seconds: float = 120.0
    ml_predictions_default_page_size: int = 25
    ml_predictions_max_page_size: int = 200
    ml_predict_max_batch_size: int = 200

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def database_target(self) -> Path | str:
        """PostgreSQL URL when configured, otherwise the SQLite file path."""
        if self.database_url and self.database_url.strip():
            return self.database_url.strip()
        return self.database_path

    @property
    def trusted_host_list(self) -> list[str]:
        return [host.strip() for host in self.trusted_hosts.split(",") if host.strip()] or ["*"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
