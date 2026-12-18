"""Server-side storage for assistant provider API keys, one per account.

Keys are never stored in the database, returned by the API or logged.
Resolution order for a user:

1. ``ASSISTANT_API_KEY`` environment variable (global override, nothing on disk),
2. that user's entry in the secrets file,
3. a ``legacy`` entry written before multi-user support.

The secrets file is git-ignored, written atomically with best-effort ``0600``
permissions. Windows ignores POSIX permission bits, so protection there relies
on the user profile ACLs; this is documented rather than overstated.
"""

import json
import logging
import os
from pathlib import Path

logger = logging.getLogger("datalens.assistant")

ENV_VAR = "ASSISTANT_API_KEY"


class AssistantSecretStore:
    def __init__(self, path: Path) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def _read_file(self) -> dict[str, str]:
        if not self._path.is_file():
            return {}
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            logger.warning("The assistant secrets file is unreadable; ignoring it.")
            return {}
        if not isinstance(payload, dict):
            return {}
        keys = payload.get("api_keys")
        if isinstance(keys, dict):
            return {str(name): str(value) for name, value in keys.items() if value}
        legacy = payload.get("api_key")
        return {"legacy": str(legacy)} if legacy else {}

    def get(self, user_id: str) -> str | None:
        from_env = os.environ.get(ENV_VAR)
        if from_env and from_env.strip():
            return from_env.strip()
        keys = self._read_file()
        return keys.get(user_id) or keys.get("legacy")

    def source(self, user_id: str) -> str | None:
        if os.environ.get(ENV_VAR, "").strip():
            return "environment"
        keys = self._read_file()
        if keys.get(user_id) or keys.get("legacy"):
            return "file"
        return None

    def _write(self, keys: dict[str, str]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_name(f".{self._path.name}.tmp")
        try:
            temp.write_text(json.dumps({"api_keys": keys}), encoding="utf-8")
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

    def set(self, user_id: str, api_key: str) -> None:
        keys = self._read_file()
        keys[user_id] = api_key
        self._write(keys)

    def clear(self, user_id: str) -> None:
        keys = self._read_file()
        changed = keys.pop(user_id, None) is not None
        if changed:
            if keys:
                self._write(keys)
            else:
                self.clear_all()

    def clear_all(self) -> None:
        try:
            if self._path.exists():
                self._path.unlink()
        except OSError:  # pragma: no cover - defensive
            logger.warning("Could not remove the assistant secrets file.")
