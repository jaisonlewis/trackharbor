"""Audit logging middleware and helpers.

Project Document v0.3 §16 requires audit logs for security-relevant
actions. This module provides:

1. ``AuditLogMiddleware`` — logs every request with method, path, status,
   client IP, and user ID (if extractable).
2. ``log_audit_event`` — a helper for logging specific security events
   (login success/failure, device pairing, metadata changes, etc.).

Audit events are emitted via structlog with an ``audit`` event key so they
can be filtered and routed to a separate audit log file by the logging
configuration.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from ..logging import get_logger

log = get_logger("trackharbor.audit")

# Paths that are considered security-relevant and always logged at INFO.
_SECURITY_PATHS = {
    "/api/v1/users",
    "/api/v1/invitations",
    "/api/v1/invitations/redeem",
    "/api/v1/connectivity/pair",
    "/api/v1/devices",
    "/api/v1/metadata",
    "/api/v1/integrity",
    "/rest/ping.view",
}


class AuditLogMiddleware(BaseHTTPMiddleware):
    """Log every API request as an audit event."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        path = request.url.path
        # Skip health/docs noise.
        if path in ("/health", "/", "/api/docs", "/api/openapi.json", "/api/redoc"):
            return await call_next(request)

        method = request.method
        client = request.client.host if request.client else "unknown"
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            client = forwarded.split(",")[0].strip()

        response = await call_next(request)
        status = response.status_code

        # Extract user ID from query params or headers (best-effort).
        user_id: str | None = None
        u_param = request.query_params.get("u")
        if u_param:
            user_id = u_param
        else:
            auth = request.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                user_id = "bearer"

        event_data: dict[str, Any] = {
            "method": method,
            "path": path,
            "status": status,
            "client": client,
        }
        if user_id:
            event_data["user"] = user_id

        # Log security-relevant paths at INFO; others at DEBUG.
        is_security = any(path.startswith(p) for p in _SECURITY_PATHS)
        if is_security or status >= 400:
            log.info("audit.request", **event_data)
        else:
            log.debug("audit.request", **event_data)

        return response


def log_audit_event(
    event: str,
    *,
    user_id: int | str | None = None,
    resource: str | None = None,
    action: str | None = None,
    detail: str | None = None,
    client: str | None = None,
    **extra: Any,
) -> None:
    """Log a specific security audit event.

    Examples:
        log_audit_event("user.login_success", user_id=42, client="10.0.0.1")
        log_audit_event("user.login_failed", detail="bad password", client="10.0.0.1")
        log_audit_event("device.paired", user_id=42, resource="device:5")
        log_audit_event("metadata.changed", user_id=1, resource="track:99", action="lock")
    """
    data: dict[str, Any] = {}
    if user_id is not None:
        data["user_id"] = user_id
    if resource:
        data["resource"] = resource
    if action:
        data["action"] = action
    if detail:
        data["detail"] = detail
    if client:
        data["client"] = client
    data.update(extra)
    log.info(f"audit.{event}", **data)
