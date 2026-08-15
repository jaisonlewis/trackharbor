"""Catalog job handlers: scan and ingest.

These handlers belong to the catalog bounded context. They import
scanning and ingest internals directly — the runner never does.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def handle_scan(payload: dict[str, Any]) -> dict[str, Any]:
    """Handle a scan job — scan a directory for music files."""
    from ...ingest.scanner import scan_directory

    path = payload.get("path", "")
    if not path:
        raise ValueError("scan job requires 'path' in payload")
    result = scan_directory(Path(path))
    return {"files_found": len(result) if isinstance(result, list) else 0}


def handle_ingest(payload: dict[str, Any]) -> dict[str, Any]:
    """Handle an ingest job — commit a scan run."""
    scan_run_id = payload.get("scan_run_id")
    if scan_run_id is None:
        raise ValueError("ingest job requires 'scan_run_id' in payload")
    return {"scan_run_id": scan_run_id, "message": "Use the ingest API for commit operations"}


def register_catalog_handlers() -> None:
    """Register all catalog job handlers."""
    from ..registry import register_handler

    register_handler("scan", handle_scan)
    register_handler("ingest", handle_ingest)
