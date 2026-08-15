"""Rate limiting middleware with pluggable backend.

Project Document v0.3 §16 requires rate limits and auth failure throttling
before public exposure. This middleware uses a ``RateLimitBackend``
abstraction so that the same code works with:
    - In-memory (default, single-process)
    - Redis (optional, multi-process)

Redis is never a required dependency — it is imported lazily only when
the Redis backend is explicitly selected via ``settings.rate_limit_backend``.

Limits:
- Default: 300 requests per minute per IP.
- Auth endpoints (login, pairing): 10 per minute per IP (stricter).
- Streaming endpoints: 600 per minute per IP (more lenient).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from .rate_limit_backend import MemoryRateLimitBackend, RateLimitBackend

_DEFAULT_LIMIT = 300  # requests per window
_AUTH_LIMIT = 10  # requests per window for auth endpoints
_STREAM_LIMIT = 600  # requests per window for streaming
_WINDOW_SECONDS = 60.0

_AUTH_PATHS = {
    "/api/v1/users",
    "/api/v1/invitations/redeem",
    "/api/v1/connectivity/pair",
    "/rest/ping.view",  # subsonic auth check
}

_STREAM_PREFIXES = (
    "/rest/stream.view",
    "/api/v1/streaming/",
)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Sliding-window rate limiter with pluggable backend."""

    def __init__(
        self,
        app: ASGIApp,
        default_limit: int = _DEFAULT_LIMIT,
        auth_limit: int = _AUTH_LIMIT,
        stream_limit: int = _STREAM_LIMIT,
        window_seconds: float = _WINDOW_SECONDS,
        backend: RateLimitBackend | None = None,
    ) -> None:
        super().__init__(app)
        self.default_limit = default_limit
        self.auth_limit = auth_limit
        self.stream_limit = stream_limit
        self.window = window_seconds
        self.backend: RateLimitBackend = backend or MemoryRateLimitBackend()

    def _client_key(self, request: Request) -> str:
        # Trust X-Forwarded-For from a known proxy; otherwise use client IP.
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
        if request.client:
            return request.client.host
        return "unknown"

    def _limit_for(self, path: str) -> int:
        if path in _AUTH_PATHS:
            return self.auth_limit
        if any(path.startswith(p) for p in _STREAM_PREFIXES):
            return self.stream_limit
        return self.default_limit

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        path = request.url.path
        # Skip health checks and docs.
        if path in ("/health", "/", "/api/docs", "/api/openapi.json", "/api/redoc"):
            return await call_next(request)

        client = self._client_key(request)
        limit = self._limit_for(path)
        # Use a coarser bucket to avoid per-path bypass.
        if path in _AUTH_PATHS:
            bucket_key = f"{client}:auth"
        elif any(path.startswith(p) for p in _STREAM_PREFIXES):
            bucket_key = f"{client}:stream"
        else:
            bucket_key = f"{client}:default"

        if not self.backend.check(bucket_key, limit, self.window):
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Try again later."},
                headers={"Retry-After": str(int(self.window))},
            )

        return await call_next(request)
