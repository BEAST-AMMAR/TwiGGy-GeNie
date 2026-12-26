"""Simple in-memory sliding-window rate limiter (per-token and per-IP).

NOTE (RELIABILITY.md L1/L6): Single-instance monolith uses process memory;
for multi-instance horizontal scaling, swap backend to Redis.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from app.domain.exceptions import DomainError


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(q[0] + window_seconds - now))
                raise DomainError(
                    "RATE_LIMITED",
                    f"Too many requests. Please wait {retry_after} seconds and try again.",
                    status_code=429,
                    details={"retry_after": retry_after},
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()
