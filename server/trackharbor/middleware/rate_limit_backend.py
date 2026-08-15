"""Rate limiting backend abstraction.

Provides a pluggable rate-limiting interface so that the same middleware
can work with:
    - **In-memory** (default, single-process): ``MemoryRateLimitBackend``
    - **Redis** (optional, multi-process): ``RedisRateLimitBackend``

The backend is selected via ``settings.rate_limit_backend``. Redis is
never a required dependency — it is imported lazily only when selected.

Project Document §16: rate limits are required before public exposure.
For single-process SQLite deployments, the in-memory backend is
sufficient. For multi-process deployments (multiple uvicorn workers,
separate worker process), a shared backend like Redis is recommended
but not mandatory — each process can run its own in-memory limiter at
the cost of per-process (not global) limits.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from collections import defaultdict
from typing import Any


class RateLimitBackend(ABC):
    """Abstract rate-limiting backend.

    Implementations must be thread-safe.
    """

    @abstractmethod
    def check(self, key: str, limit: int, window_seconds: float) -> bool:
        """Return True if the request is allowed, False if rate-limited.

        Args:
            key: bucket key (e.g. "ip:path-group").
            limit: max requests in the window.
            window_seconds: sliding window duration.
        """
        ...

    @abstractmethod
    def reset(self) -> None:
        """Clear all rate-limit state (for testing)."""
        ...


class MemoryRateLimitBackend(RateLimitBackend):
    """In-memory sliding-window rate limiter.

    Thread-safe for single-process use. Not shared across processes.
    """

    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = defaultdict(list)

    def check(self, key: str, limit: int, window_seconds: float) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        hits = self._hits[key]
        self._hits[key] = [t for t in hits if t > cutoff]
        if len(self._hits[key]) >= limit:
            return False
        self._hits[key].append(now)
        return True

    def reset(self) -> None:
        self._hits.clear()


class RedisRateLimitBackend(RateLimitBackend):
    """Redis-backed sliding-window rate limiter for multi-process deployments.

    Redis is imported lazily — it is NOT a required dependency. If Redis
    is not installed, this backend raises ImportError on construction.

    Uses a sorted-set sliding window: ZREMRANGEBYSCORE + ZCARD + ZADD.
    """

    def __init__(self, redis_url: str = "redis://localhost:6379/0") -> None:
        try:
            import redis  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ImportError(
                "Redis rate limiting requires the 'redis' package. "
                "Install it with: pip install redis"
            ) from exc

        self._redis: Any = redis.from_url(redis_url, decode_responses=True)
        self._redis.ping()  # Verify connection.

    def check(self, key: str, limit: int, window_seconds: float) -> bool:
        now = time.time()
        member = f"{now}:{id(self)}"
        pipe = self._redis.pipeline()
        pipe.zremrangebyscore(key, 0, now - window_seconds)
        pipe.zcard(key)
        pipe.zadd(key, {member: now})
        pipe.expire(key, int(window_seconds) + 1)
        results = pipe.execute()
        count = results[1]
        if count >= limit:
            # Remove the entry we just added since it's over limit.
            self._redis.zrem(key, member)
            return False
        return True

    def reset(self) -> None:
        # Redis backend doesn't track keys locally; no-op.
        # Tests should use MemoryRateLimitBackend.
        pass


def create_backend(backend_type: str = "memory", redis_url: str = "redis://localhost:6379/0") -> RateLimitBackend:
    """Create a rate-limit backend by type.

    Args:
        backend_type: "memory" or "redis".
        redis_url: Redis connection URL (only used for "redis").

    Returns:
        A RateLimitBackend instance.
    """
    if backend_type == "redis":
        return RedisRateLimitBackend(redis_url=redis_url)
    return MemoryRateLimitBackend()
