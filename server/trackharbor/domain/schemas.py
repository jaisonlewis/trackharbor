"""Pydantic response models for the P0 protocol skeleton.

These mirror the schemas in ``protocols/trackharbor-openapi.yaml``. The
OpenAPI document is the source of truth for clients; these Python models
keep the server implementation type-safe and are validated against the
OpenAPI document by ``tests/test_openapi_conformance.py``.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from .. import API_VERSION_MAJOR, API_VERSION_MINOR, API_VERSION_PATCH

# --- Error envelope --------------------------------------------------------


class ErrorDetail(BaseModel):
    """A single structured error detail."""

    code: str = Field(..., description="machine-readable error code")
    message: str = Field(..., description="human-readable message")
    field: str | None = Field(default=None, description="offending field, if any")
    value: Any | None = Field(default=None, description="offending value, if any")


class ErrorEnvelope(BaseModel):
    """Standard error envelope returned by all TrackHarbor API errors."""

    error: ErrorDetail = Field(..., description="the primary error")
    details: list[ErrorDetail] = Field(default_factory=list, description="additional details")
    request_id: str | None = Field(default=None, description="correlation id")
    trace: list[str] = Field(default_factory=list, description="diagnostic trace steps")


# --- Pagination ------------------------------------------------------------


class PageMeta(BaseModel):
    """Pagination metadata for list responses."""

    page: int = Field(..., ge=1, description="current page (1-based)")
    page_size: int = Field(..., ge=1, le=1000, description="items per page")
    total: int = Field(..., ge=0, description="total items across all pages")
    total_pages: int = Field(..., ge=0, description="total number of pages")


class PaginatedEnvelope(BaseModel):
    """Generic paginated list envelope."""

    items: list[Any] = Field(default_factory=list)
    page: PageMeta


# --- Server identity & capabilities ---------------------------------------


class ApiVersion(BaseModel):
    """Versioned TrackHarbor REST API version."""

    major: int = Field(..., description="breaking-change version")
    minor: int = Field(..., description="additive-change version")
    patch: int = Field(..., description="bugfix version")
    label: str | None = Field(default=None, description="optional pre-release label")


class ServerIdentity(BaseModel):
    """Stable, self-generated server identity (plan S12 / federation)."""

    server_id: str = Field(..., description="stable server identifier")
    display_name: str = Field(..., description="human-readable server name")
    api_version: ApiVersion
    created_at: str = Field(..., description="ISO-8601 creation timestamp")


class ServerCapability(BaseModel):
    """A single named capability the server advertises."""

    name: str = Field(..., description="capability identifier, e.g. 'ripping.cd'")
    enabled: bool = Field(default=True)
    version: str | None = Field(default=None, description="capability version")


class ServerCapabilities(BaseModel):
    """Capability negotiation response."""

    server: ServerIdentity
    capabilities: list[ServerCapability] = Field(default_factory=list)
    # OpenSubsonic compatibility (plan rule 0.1.10).
    open_subsonic: bool = Field(default=False, description="OpenSubsonic-compatible endpoints")
    open_subsonic_version: str | None = Field(default=None)


# --- Authentication --------------------------------------------------------


class AuthScheme(BaseModel):
    """An authentication scheme the server accepts."""

    scheme: str = Field(..., description="scheme id, e.g. 'bearer', 'pairing-token'")
    description: str = Field(default="")
    header: str = Field(default="Authorization", description="HTTP header carrying the credential")


class AuthModel(BaseModel):
    """Authentication header model advertised by the server."""

    schemes: list[AuthScheme] = Field(default_factory=list)
    # The pairing flow (plan S7) issues one-time QR tokens.
    pairing_supported: bool = Field(default=False)


# --- Event / job-status ----------------------------------------------------


class JobState(BaseModel):
    """A job's lifecycle state.

    States: pending, running, completed, failed, cancelled, paused.
    """

    job_id: int
    kind: str
    state: str = Field(..., description="pending|running|completed|failed|cancelled|paused")
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    progress: float | None = Field(default=None, ge=0.0, le=1.0)
    error: str | None = None
    result: dict[str, Any] | None = None


class EventEnvelope(BaseModel):
    """A server-side event (job state change, scan progress, etc.)."""

    event_id: str = Field(..., description="unique event id")
    event_type: str = Field(..., description="dotted event type, e.g. 'job.state_changed'")
    occurred_at: str = Field(..., description="ISO-8601 timestamp")
    payload: dict[str, Any] = Field(default_factory=dict)


# --- Health ----------------------------------------------------------------


class HealthStatus(BaseModel):
    """Health probe response (S0)."""

    status: str = Field(..., description="healthy|degraded|unhealthy")
    version: str = Field(..., description="server software version")
    api_version: ApiVersion
    database: str = Field(..., description="database connectivity state")
    uptime_seconds: float | None = None


# --- Default factory for the current API version --------------------------


def current_api_version() -> ApiVersion:
    return ApiVersion(major=API_VERSION_MAJOR, minor=API_VERSION_MINOR, patch=API_VERSION_PATCH)
