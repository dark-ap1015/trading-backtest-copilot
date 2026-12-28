"""A small in-memory rate limiter for sign in and sign up.

Counts live in this process, so they reset on restart and are not shared between
servers. That is enough for one server; use a shared store before running several.
"""

import math
import threading
import time
from collections import deque

from backend.settings import settings


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int):
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque[float]:
        hits = self._hits.get(key, deque())
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        return hits

    def retry_after(self, key: str) -> int:
        """Seconds until another attempt is allowed; 0 means go ahead."""
        now = time.monotonic()
        with self._lock:
            hits = self._recent(key, now)
            return math.ceil(hits[0] + self.window - now) if len(hits) >= self.limit else 0

    def record(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            # Forget expired keys so the store cannot grow forever.
            for old in [k for k in self._hits if not self._recent(k, now)]:
                del self._hits[old]
            self._hits.setdefault(key, deque()).append(now)

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


FIFTEEN_MINUTES = 15 * 60
login_failures_by_account = RateLimiter(limit=8, window_seconds=FIFTEEN_MINUTES)
login_failures_by_ip = RateLimiter(limit=40, window_seconds=FIFTEEN_MINUTES)
signups_by_ip = RateLimiter(limit=10, window_seconds=60 * 60)
signup_emails = RateLimiter(limit=settings.signup_emails_per_day, window_seconds=24 * 60 * 60)  # everyone together
