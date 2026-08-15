"""Job handler registry for the worker.

Provides a type-safe registry for job handlers. Feature modules register
handlers for their job kinds; the runner looks up handlers by job kind.

This decouples the runner from feature-specific handler implementations.
The runner never imports MusicBrainz, FFmpeg, scanning, ripping, or
analysis internals — it only calls handlers through the registry.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

# Type alias for job handler functions.
JobHandler = Callable[[dict[str, Any]], dict[str, Any]]

# Global handler registry: maps job kind -> handler function.
_HANDLERS: dict[str, JobHandler] = {}


class JobHandlerProtocol(Protocol):
    """Protocol for job handlers."""

    def __call__(self, payload: dict[str, Any]) -> dict[str, Any]: ...


def register_handler(kind: str, handler: JobHandler) -> None:
    """Register a job handler function for a job kind.

    Args:
        kind: the job kind string (e.g. "scan", "analysis", "rip").
        handler: a callable that takes a payload dict and returns a
            result dict. Raises on failure.
    """
    _HANDLERS[kind] = handler


def get_handler(kind: str) -> JobHandler | None:
    """Look up the handler for a job kind.

    Returns None if no handler is registered for the given kind.
    """
    return _HANDLERS.get(kind)


def clear_handlers() -> None:
    """Clear all registered handlers (for testing)."""
    _HANDLERS.clear()
