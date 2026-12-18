"""Server-side storage for the assistant provider API key.

The key is never stored in the database, never returned by the API and never
logged. Resolution order:

1. ``ASSISTANT_API_KEY`` environment variable (nothing is written to disk),
2. the secrets file (git-ignored, best-effort ``0600`` permissions, atomic
   writes).

Windows ignores POSIX permission bits, so the file protection there relies on
the user profile directory ACLs; this is documented rather than overstated.
"""

import json
import logging
import os
from pathlib import Path

logger = logging.getLogger("dataworkbench.assistant")

ENV_VAR = "ASSISTANT_API_KEY"


class AssistantSecretStore:
    def __init__(self, path: Path) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def _read_file(self) -> str | None:
        if not self._path.is_file():
            return None
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            logger.warning("The assistant secrets file is unreadable; ignoring it.")
            return None
        value = payload.get("api_key") if isinstance(payload, dict) else None
        return str(value) if value else None

    def get(self) -> str | None:
        """Return the configured key (environment first, then the file)."""
        from_env = os.environ.get(ENV_VAR)
        if from_env and from_env.strip():
            return from_env.strip()
        return self._read_file()

    def source(self) -> str | None:
        if os.environ.get(ENV_VAR, "").strip():
            return "environment"
        return "file" if self._read_file() else None

    def set(self, api_key: str) -> None:
        """Persist the key atomically with best-effort restricted permissions."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_name(f".{self._path.name}.tmp")
        try:
            temp.write_text(json.dumps({"api_key": api_key}), encoding="utf-8")
            try:
                os.chmod(temp, 0o600)
            except OSError:  # pragma: no cover - platform dependent
                logger.debug("Could not restrict secrets file permissions.")
            os.replace(temp, self._path)
        finally:
            if temp.exists():
                try:
                    temp.unlink()
                except OSError:  # pragma: no cover - defensive
                    pass

    def clear(self) -> None:
        try:
            if self._path.exists():
                self._path.unlink()
        except OSError:  # pragma: no cover - defensive
            logger.warning("Could not remove the assistant secrets file.")
