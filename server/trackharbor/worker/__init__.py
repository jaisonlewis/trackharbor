"""S12: Background worker service for processing jobs from the jobs table.

This package is split into focused modules:
    - ``registry``: job handler registry (register_handler, get_handler)
    - ``claiming``: DB-specific atomic job claiming
    - ``lease``: heartbeat updates and abandoned-job recovery
    - ``runner``: job execution loop and CLI entrypoint
    - ``handlers``: feature-owned job handlers (catalog, radio, ripping,
      playback, maintenance)

The runner executes handlers through the registry and never imports
feature-specific logic (MusicBrainz, FFmpeg, scanning, ripping,
analysis) directly.

Usage::

    python -m trackharbor.worker
    python -m trackharbor.worker --kinds ingest,analysis
    python -m trackharbor.worker --lease-seconds 300 --heartbeat-interval 30
"""

from __future__ import annotations

# Re-export public API for backward compatibility.
from .claiming import claim_next_job, generate_worker_id, is_postgresql, is_sqlite
from .lease import recover_abandoned_jobs, update_heartbeat
from .registry import clear_handlers, get_handler, register_handler

# Re-export _execute_job for test compatibility (tests import it directly).
from .runner import _execute_job, main, run_worker, stop_worker

# Backward-compatible aliases (tests import these from worker.__init__).
_claim_next_job = claim_next_job
_generate_worker_id = generate_worker_id
_is_sqlite = is_sqlite
_is_postgresql = is_postgresql
_recover_abandoned_jobs = recover_abandoned_jobs
_update_heartbeat = update_heartbeat

__all__ = [
    "_claim_next_job",
    "_execute_job",
    "_generate_worker_id",
    "_is_postgresql",
    "_is_sqlite",
    "_recover_abandoned_jobs",
    "_update_heartbeat",
    "claim_next_job",
    "clear_handlers",
    "generate_worker_id",
    "get_handler",
    "is_postgresql",
    "is_sqlite",
    "main",
    "recover_abandoned_jobs",
    "register_handler",
    "run_worker",
    "stop_worker",
    "update_heartbeat",
]
