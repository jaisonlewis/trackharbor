"""Error envelope helpers and FastAPI exception handlers.

Every TrackHarbor API error returns the standard :class:`ErrorEnvelope`
(see ``protocols/trackharbor-openapi.yaml``). This keeps client error
parsing uniform across the OpenSubsonic-compatible surface and the
TrackHarbor-specific REST API.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..domain.schemas import ErrorDetail, ErrorEnvelope


class TrackHarborError(Exception):
    """Base class for TrackHarbor domain errors.

    ``code`` is a stable machine-readable code; ``status_code`` is the HTTP
    status to return. Subclasses set sensible defaults.
    """

    code: str = "trackharbor.error"
    status_code: int = 500

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        field: str | None = None,
        value: Any | None = None,
        details: list[ErrorDetail] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.field = field
        self.value = value
        self.details = details or []


class NotFoundError(TrackHarborError):
    code = "trackharbor.not_found"
    status_code = 404


class ConflictError(TrackHarborError):
    code = "trackharbor.conflict"
    status_code = 409


class ValidationError(TrackHarborError):
    code = "trackharbor.validation"
    status_code = 422


class UnauthorizedError(TrackHarborError):
    code = "trackharbor.unauthorized"
    status_code = 401


def _envelope_from_error(exc: TrackHarborError, request_id: str | None) -> ErrorEnvelope:
    primary = ErrorDetail(code=exc.code, message=exc.message, field=exc.field, value=exc.value)
    return ErrorEnvelope(error=primary, details=exc.details, request_id=request_id)


def register_error_handlers(app: FastAPI) -> None:
    """Register handlers that emit the standard error envelope."""

    @app.exception_handler(TrackHarborError)
    async def _trackharbor_error_handler(request: Request, exc: TrackHarborError) -> JSONResponse:
        request_id = request.headers.get("x-request-id")
        envelope = _envelope_from_error(exc, request_id)
        return JSONResponse(status_code=exc.status_code, content=envelope.model_dump(mode="json"))

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        request_id = request.headers.get("x-request-id")
        envelope = ErrorEnvelope(
            error=ErrorDetail(
                code=f"trackharbor.http_{exc.status_code}",
                message=str(exc.detail) if exc.detail else "HTTP error",
            ),
            request_id=request_id,
        )
        return JSONResponse(status_code=exc.status_code, content=envelope.model_dump(mode="json"))

    @app.exception_handler(RequestValidationError)
    async def _validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request_id = request.headers.get("x-request-id")
        details = [
            ErrorDetail(
                code="trackharbor.validation",
                message=str(err.get("msg", "invalid value")),
                field=".".join(str(loc) for loc in err.get("loc", []) if loc != "body"),
                value=err.get("input"),
            )
            for err in exc.errors()
        ]
        primary = (
            details[0]
            if details
            else ErrorDetail(code="trackharbor.validation", message="request validation failed")
        )
        envelope = ErrorEnvelope(
            error=primary, details=details[1:] if details else [], request_id=request_id
        )
        return JSONResponse(status_code=422, content=envelope.model_dump(mode="json"))
