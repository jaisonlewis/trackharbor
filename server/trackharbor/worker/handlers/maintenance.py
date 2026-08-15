"""Maintenance job handlers: export/backup.

These handlers belong to the maintenance bounded context. They import
backup internals directly — the runner never does.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def handle_export(payload: dict[str, Any]) -> dict[str, Any]:
    """Handle an export job."""
    from ...analysis.backup import export_all
    from ...config import get_settings
    from ...db.session import make_engine

    settings = get_settings()
    output_dir = payload.get("output_dir", "/data/exports")
    engine = make_engine(settings=settings)
    result: dict[str, Any] = export_all(engine, Path(settings.music_root or "."), Path(output_dir), settings)
    return result


def register_maintenance_handlers() -> None:
    """Register all maintenance job handlers."""
    from ..registry import register_handler

    register_handler("export", handle_export)
