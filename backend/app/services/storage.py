"""Safe local storage for uploaded dataset files.

Security invariants:
- The client-supplied filename is NEVER used as a storage path.
- Stored filenames are server-generated (``<uuid>.csv``).
- Every resolved path is verified to stay inside the datasets directory,
  which prevents path traversal.
"""

import re
from pathlib import Path


class DatasetStorage:
    def __init__(self, datasets_dir: Path) -> None:
        self._dir = Path(datasets_dir)
        self._dir.mkdir(parents=True, exist_ok=True)

    @property
    def directory(self) -> Path:
        return self._dir

    def path_for(self, stored_filename: str) -> Path:
        """Resolve a stored filename, refusing anything outside the data dir."""
        if Path(stored_filename).name != stored_filename:
            raise ValueError("Invalid stored filename.")
        path = (self._dir / stored_filename).resolve()
        if path.parent != self._dir.resolve():
            raise ValueError("Stored path escapes the datasets directory.")
        return path

    def delete(self, stored_filename: str) -> None:
        try:
            self.path_for(stored_filename).unlink(missing_ok=True)
        except (ValueError, OSError):
            pass


_UNSAFE_CHARS = re.compile(r"[^\w.\- ]+", re.UNICODE)


def sanitize_display_filename(filename: str) -> str:
    """Reduce an uploaded filename to a safe, display-only basename."""
    name = Path(filename or "").name.strip()
    name = _UNSAFE_CHARS.sub("_", name)
    return name or "dataset.csv"
