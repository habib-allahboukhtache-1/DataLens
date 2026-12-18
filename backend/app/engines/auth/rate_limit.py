"""In-process sliding-window limiter for login attempts.

The application is a single-instance deployment (SQLite), so a process-local
limiter is sufficient; the state is intentionally not persisted.
"""

import threading
import time
from collections import deque


class AttemptLimiter:
    def __init__(self, max_attempts: int = 5, window_seconds: float = 900.0) -> None:
        self._max_attempts = max(1, max_attempts)
        self._window = max(1.0, window_seconds)
        self._attempts: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        attempts = self._attempts.setdefault(key, deque())
        cutoff = now - self._window
        while attempts and attempts[0] < cutoff:
            attempts.popleft()
        return attempts

    def retry_after(self, key: str) -> float | None:
        """Seconds until the next attempt is allowed, or None if not limited."""
        with self._lock:
            now = time.monotonic()
            attempts = self._prune(key, now)
            if len(attempts) < self._max_attempts:
                return None
            return max(0.0, attempts[0] + self._window - now)

    def record_failure(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            self._prune(key, now).append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._attempts.clear()
