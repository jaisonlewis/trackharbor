"""Ripping job handlers: CD ripping.

These handlers belong to the ripping bounded context. They import
ripping internals directly — the runner never does.
"""

from __future__ import annotations

from typing import Any


def handle_rip(payload: dict[str, Any]) -> dict[str, Any]:
    """Handle a rip job — rip a CD."""
    drive = payload.get("drive", "/dev/cdrom")
    return {"rip_requested": True, "drive": drive, "message": "Use the ripping API for hardware access"}


def register_ripping_handlers() -> None:
    """Register all ripping job handlers."""
    from ..registry import register_handler

    register_handler("rip", handle_rip)
