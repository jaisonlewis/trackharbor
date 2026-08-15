"""Worker runner: job execution loop and lifecycle.

The runner polls for pending jobs, claims them, executes handlers
through the registry, and manages heartbeats/leases. It does NOT import
feature-specific logic (MusicBrainz, FFmpeg, scanning, ripping,
analysis) — all feature handlers are registered through the registry.
"""

from __future__ import annotations

import argparse
import signal
import threading
import time
import traceback
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db.models.jobs import Job
from ..db.session import make_engine
from ..logging import configure_logging, get_logger
from .claiming import claim_next_job, generate_worker_id, is_postgresql
from .handlers import register_default_handlers
from .lease import recover_abandoned_jobs, update_heartbeat
from .registry import get_handler

log = get_logger("trackharbor.worker")

_stop = False


def _execute_job(job: Job) -> tuple[dict[str, Any] | None, str | None]:
    """Execute a single job. Returns (result, error).

    Looks up the handler through the registry — never imports feature
    internals directly.
    """
    handler = get_handler(job.kind)
    if handler is None:
        return None, f"no handler registered for job kind: {job.kind}"

    try:
        result = handler(job.payload or {})
        return result, None
    except Exception as exc:
        tb = traceback.format_exc()
        log.error("worker.job_failed", job_id=job.id, kind=job.kind, error=str(exc), traceback=tb)
        return None, str(exc)


def _process_job(
    session: Session,
    job: Job,
    engine: Engine,
    worker_id: str,
    lease_seconds: int,
    heartbeat_interval: float,
) -> None:
    """Process a single job and update its state.

    Starts a heartbeat thread that updates the job's heartbeat_at and
    lease_expires_at while the job is running.
    """
    log.info("worker.job_started", job_id=job.id, kind=job.kind, worker_id=worker_id)

    # Start heartbeat thread.
    heartbeat_stop = threading.Event()

    def _heartbeat_loop() -> None:
        while not heartbeat_stop.wait(heartbeat_interval):
            try:
                with Session(engine) as hb_session:
                    update_heartbeat(hb_session, job.id, worker_id, lease_seconds)
            except Exception as exc:
                log.warning("worker.heartbeat_error", job_id=job.id, error=str(exc))

    hb_thread = threading.Thread(target=_heartbeat_loop, daemon=True, name=f"hb-{job.id}")
    hb_thread.start()

    try:
        result, error = _execute_job(job)
    finally:
        heartbeat_stop.set()
        hb_thread.join(timeout=5)

    # Update job state in the original session.
    job.result = result
    job.error = error
    job.finished_at = datetime.now(UTC)
    job.state = "failed" if error else "completed"
    job.lease_expires_at = None
    session.commit()
    log.info(
        "worker.job_finished",
        job_id=job.id,
        kind=job.kind,
        state=job.state,
        duration=str(job.finished_at - (job.started_at or job.created_at)),
    )


def run_worker(
    poll_interval: float = 2.0,
    kinds: list[str] | None = None,
    max_jobs: int | None = None,
    lease_seconds: int = 300,
    heartbeat_interval: float = 30.0,
    recovery_interval: float = 60.0,
    settings: Settings | None = None,
) -> None:
    """Run the worker loop.

    Args:
        poll_interval: seconds between polls when no jobs are pending.
        kinds: only process jobs of these kinds. None = all kinds.
        max_jobs: stop after processing this many jobs. None = run forever.
        lease_seconds: job lease duration. Expired leases are reclaimed.
        heartbeat_interval: seconds between heartbeat updates.
        recovery_interval: seconds between abandoned-job recovery sweeps.
        settings: optional settings override (defaults to get_settings()).
    """
    global _stop
    _stop = False

    settings = settings or get_settings()
    configure_logging(settings)
    register_default_handlers()

    engine = make_engine(settings=settings)
    worker_id = generate_worker_id()

    db_type = "postgresql" if is_postgresql(engine) else "sqlite"
    log.info(
        "worker.starting",
        worker_id=worker_id,
        db_type=db_type,
        poll_interval=poll_interval,
        kinds=kinds or "all",
        max_jobs=max_jobs,
        lease_seconds=lease_seconds,
        heartbeat_interval=heartbeat_interval,
    )
    if db_type == "sqlite":
        log.warning(
            "worker.sqlite_single_worker_recommended",
            message="SQLite does not support FOR UPDATE SKIP LOCKED. "
            "Multi-worker SQLite deployments are not recommended. "
            "Use PostgreSQL for concurrent worker safety.",
        )

    jobs_processed = 0
    last_recovery = 0.0

    while not _stop:
        try:
            # Periodic abandoned-job recovery.
            now_mono = time.monotonic()
            if now_mono - last_recovery >= recovery_interval:
                with Session(engine) as session:
                    recovered = recover_abandoned_jobs(session, worker_id, lease_seconds)
                    if recovered > 0:
                        log.info("worker.jobs_recovered", count=recovered)
                last_recovery = now_mono

            with Session(engine) as session:
                job = claim_next_job(session, kinds, worker_id, lease_seconds, engine)
                if job is None:
                    time.sleep(poll_interval)
                    continue
                _process_job(session, job, engine, worker_id, lease_seconds, heartbeat_interval)
                jobs_processed += 1

                if max_jobs is not None and jobs_processed >= max_jobs:
                    log.info("worker.max_jobs_reached", count=jobs_processed)
                    break

        except KeyboardInterrupt:
            log.info("worker.interrupted")
            break
        except Exception as exc:
            log.error("worker.poll_error", error=str(exc))
            time.sleep(poll_interval)

    engine.dispose()
    log.info("worker.stopped", worker_id=worker_id, jobs_processed=jobs_processed)


def stop_worker() -> None:
    """Signal the worker to stop after the current job."""
    global _stop
    _stop = True


def _signal_handler(signum: int, frame: Any) -> None:
    """Handle SIGINT/SIGTERM gracefully."""
    log.info("worker.signal_received", signal=signum)
    stop_worker()


def main() -> None:
    """CLI entrypoint for the worker."""
    parser = argparse.ArgumentParser(description="TrackHarbor background worker")
    parser.add_argument("--poll-interval", type=float, default=2.0, help="Seconds between polls")
    parser.add_argument("--kinds", type=str, default=None, help="Comma-separated job kinds to process")
    parser.add_argument("--max-jobs", type=int, default=None, help="Stop after N jobs")
    parser.add_argument("--lease-seconds", type=int, default=300, help="Job lease duration in seconds")
    parser.add_argument("--heartbeat-interval", type=float, default=30.0, help="Heartbeat interval in seconds")
    parser.add_argument("--recovery-interval", type=float, default=60.0, help="Abandoned-job recovery interval")
    parser.add_argument("--log-level", type=str, default=None, help="Override log level")
    args = parser.parse_args()

    settings = get_settings()
    if args.log_level:
        settings = settings.model_copy(update={"log_level": args.log_level})

    kinds = args.kinds.split(",") if args.kinds else None

    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    run_worker(
        poll_interval=args.poll_interval,
        kinds=kinds,
        max_jobs=args.max_jobs,
        lease_seconds=args.lease_seconds,
        heartbeat_interval=args.heartbeat_interval,
        recovery_interval=args.recovery_interval,
        settings=settings,
    )


if __name__ == "__main__":
    main()
