"""Ingest API endpoints (S1).

POST   /api/v1/ingest/scan           — start a read-only scan (dry-run)
GET    /api/v1/ingest/scans           — list all scan runs
GET    /api/v1/ingest/scans/{id}      — get scan status + manifest summary
POST   /api/v1/ingest/scans/{id}/cancel — cancel a running scan
POST   /api/v1/ingest/scans/{id}/commit — commit the proposed moves
GET    /api/v1/ingest/scans/{id}/manifest — get the full import manifest
POST   /api/v1/ingest/recover         — check/recover an interrupted commit
POST   /api/v1/ingest/rollback        — roll back the last commit
POST   /api/v1/ingest/rebuild         — rebuild DB from metadata.json sidecars
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.engine import Engine

from ..config import get_settings
from ..db.session import get_session
from ..ingest.commit import CommitResult, commit_manifest, recover_commit, rollback_commit
from ..ingest.library_index import index_manifest, rebuild_from_sidecars
from ..ingest.manifest import build_manifest
from ..ingest.scanner import scan_directory
from ..logging import get_logger
from .deps import get_engine_dependency

log = get_logger("trackharbor.api.ingest")

router = APIRouter(prefix="/api/v1/ingest", tags=["ingest"])


# --- Request / response models --------------------------------------------


class ScanRequest(BaseModel):
    """Request body for POST /api/v1/ingest/scan."""

    source_path: str | None = Field(
        default=None,
        description="External directory to scan (import source). Defaults to settings.music_root.",
    )
    # Backwards-compatible alias.
    music_root: str | None = Field(
        default=None,
        description="Deprecated alias for source_path.",
    )
    auto_import: bool = Field(
        default=False,
        description="If true, files are copied to the library root and indexed "
        "automatically as they are scanned (parallel). No manual commit needed.",
    )


class ScannedFileSummary(BaseModel):
    """Summary of a single scanned file in the manifest."""

    relative_path: str
    canonical_path: str
    needs_move: bool
    file_hash: str
    codec: str | None = None
    duration: float | None = None
    has_embedded_artwork: bool = False
    artist: str
    album: str
    title: str
    track_number: int | None = None
    year: int | None = None


class ScanResponse(BaseModel):
    """Response from POST /api/v1/ingest/scan."""

    scan_run_id: int
    state: str
    file_count: int
    summary: dict[str, Any]
    files: list[ScannedFileSummary]
    errors: list[str] = Field(default_factory=list)


class ScanStatusResponse(BaseModel):
    """Response from GET /api/v1/ingest/scans/{id}."""

    scan_run_id: int
    state: str
    music_root: str
    file_count: int
    files_scanned: int = 0
    files_imported: int = 0
    files_skipped: int = 0
    current_path: str | None = None
    summary: dict[str, Any]
    error: str | None = None
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None


class CommitRequest(BaseModel):
    """Request body for POST /api/v1/ingest/scans/{id}/commit."""

    dry_run: bool = Field(
        default=True,
        description="If true, only compute the plan without moving files.",
    )


class CommitResponse(BaseModel):
    """Response from POST /api/v1/ingest/scans/{id}/commit."""

    scan_run_id: int
    dry_run: bool
    move_count: int
    skip_count: int
    errors: list[str] = Field(default_factory=list)
    sidecars_written: list[str] = Field(default_factory=list)
    moves: list[dict[str, str]] = Field(default_factory=list)


class RecoverResponse(BaseModel):
    """Response from POST /api/v1/ingest/recover."""

    status: str
    pending: list[dict[str, Any]] = Field(default_factory=list)
    done: list[dict[str, Any]] = Field(default_factory=list)
    failed: list[dict[str, Any]] = Field(default_factory=list)


class RollbackResponse(BaseModel):
    """Response from POST /api/v1/ingest/rollback."""

    status: str
    reversed: int
    errors: list[str] = Field(default_factory=list)


class RebuildResponse(BaseModel):
    """Response from POST /api/v1/ingest/rebuild."""

    status: str
    artists: int
    albums: int
    tracks: int
    audio_files: int


# --- Helpers ---------------------------------------------------------------


def _manifest_to_file_summaries(manifest: dict[str, Any]) -> list[ScannedFileSummary]:
    summaries: list[ScannedFileSummary] = []
    for entry in manifest.get("files", []):
        meta = entry["metadata"]
        summaries.append(
            ScannedFileSummary(
                relative_path=entry["relative_path"],
                canonical_path=entry["canonical_path"],
                needs_move=entry["needs_move"],
                file_hash=entry["file_hash"],
                codec=entry.get("codec"),
                duration=entry.get("duration"),
                has_embedded_artwork=entry.get("has_embedded_artwork", False),
                artist=meta["artist"],
                album=meta["album"],
                title=meta["title"],
                track_number=meta["track_number"],
                year=meta["year"],
            )
        )
    return summaries


def _commit_result_to_response(
    scan_run_id: int, dry_run: bool, result: CommitResult
) -> CommitResponse:
    return CommitResponse(
        scan_run_id=scan_run_id,
        dry_run=dry_run,
        move_count=result.move_count,
        skip_count=result.skip_count,
        errors=result.errors,
        sidecars_written=result.sidecars_written,
        moves=[{"source": m.source, "destination": m.destination} for m in result.committed],
    )


def _resolve_music_root(requested: str | None) -> Path:
    """Resolve the music root from the request or settings."""
    if requested:
        root = Path(requested)
    else:
        settings = get_settings()
        if settings.music_root is None:
            raise HTTPException(
                status_code=400,
                detail="music_root not configured. Set TRACKHARBOR_MUSIC_ROOT or provide music_root in the request.",
            )
        root = Path(settings.music_root)
    if not root.is_dir():
        raise HTTPException(status_code=404, detail=f"music_root is not a directory: {root}")
    return root


# --- Endpoints -------------------------------------------------------------


@router.post("/scan", response_model=ScanResponse)
def post_scan(
    request: ScanRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> ScanResponse:
    """Start a read-only scan of the music library.

    This is a **read-only** operation: no files are modified, moved, or
    deleted. The scan inspects every supported audio file with ffprobe,
    hashes it (SHA-256), and produces an import manifest with proposed
    canonical paths.

    The scan runs in a background thread. This endpoint returns immediately
    with ``state="running"``. Poll ``GET /api/v1/ingest/scans/{id}`` for
    progress (``files_scanned``, ``current_path``) and final state.

    The manifest is stored in the database and can be committed later via
    POST /api/v1/ingest/scans/{id}/commit.
    """
    from ..db.models.catalog import ScanRun

    # source_path is the import source (external folder to scan from).
    # music_root is a deprecated alias for backwards compatibility.
    scan_source = request.source_path or request.music_root
    music_root = _resolve_music_root(scan_source)

    # For auto-import, the library root must be configured and different
    # from the scan source (you import FROM external INTO the library).
    if request.auto_import:
        settings = get_settings()
        if settings.music_root is None:
            raise HTTPException(
                status_code=400,
                detail="library root not configured. Set it via PUT /api/v1/settings/music-root.",
            )
        library_root = Path(settings.music_root)
    else:
        library_root = music_root

    with get_session(engine) as session:
        run = ScanRun(
            music_root=str(music_root),
            state="running",
            started_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        scan_run_id = run.id
        session.commit()

    # Launch the scan in a background thread.
    db_url = str(engine.url)
    if request.auto_import:
        thread = threading.Thread(
            target=_run_auto_import_background,
            args=(scan_run_id, str(music_root), str(library_root), db_url),
            daemon=True,
        )
    else:
        thread = threading.Thread(
            target=_run_scan_background,
            args=(scan_run_id, str(music_root), db_url),
            daemon=True,
        )
    thread.start()

    # Return immediately with running state.
    return ScanResponse(
        scan_run_id=scan_run_id,
        state="running",
        file_count=0,
        summary={},
        files=[],
        errors=[],
    )


def _run_scan_background(scan_run_id: int, music_root: str, db_url: str) -> None:
    """Run a scan in a background thread, updating progress in the DB."""
    from sqlalchemy import create_engine

    from ..db.models.catalog import ImportManifest, ScanRun

    bg_engine = create_engine(db_url)
    try:
        # Check if the scan was cancelled before we start.
        with get_session(bg_engine) as session:
            row = session.get(ScanRun, scan_run_id)
            if row is None or row.state == "cancelled":
                return

        def progress_cb(files_scanned: int, current_path: str) -> None:
            with get_session(bg_engine) as session:
                r = session.get(ScanRun, scan_run_id)
                if r is not None and r.state == "running":
                    r.files_scanned = files_scanned
                    r.current_path = current_path
                    session.commit()

        def cancel_cb() -> bool:
            with get_session(bg_engine) as session:
                r = session.get(ScanRun, scan_run_id)
                if r is not None and r.state == "cancelled":
                    return True
            return False

        try:
            scan_result = scan_directory(
                Path(music_root),
                progress_callback=progress_cb,
                cancel_check=cancel_cb,
            )
            manifest = build_manifest(scan_result)
        except Exception as exc:
            with get_session(bg_engine) as session:
                r = session.get(ScanRun, scan_run_id)
                if r is not None:
                    r.state = "failed"
                    r.error = str(exc)
                    r.finished_at = datetime.now(UTC)
                    session.commit()
            log.error("scan.background_failed", scan_run_id=scan_run_id, error=str(exc))
            return

        with get_session(bg_engine) as session:
            r = session.get(ScanRun, scan_run_id)
            if r is None:
                return
            if r.state == "cancelled":
                return
            r.state = "completed"
            r.file_count = scan_result.file_count
            r.files_scanned = scan_result.file_count
            r.current_path = None
            r.summary = scan_result.summary
            r.finished_at = datetime.now(UTC)

            manifest_row = ImportManifest(scan_run_id=scan_run_id, manifest=manifest)
            session.add(manifest_row)
            session.commit()

        log.info("scan.background_complete", scan_run_id=scan_run_id, files=scan_result.file_count)
    finally:
        bg_engine.dispose()


def _run_auto_import_background(
    scan_run_id: int,
    source_root: str,
    library_root: str,
    db_url: str,
) -> None:
    """Run a parallel auto-import in a background thread."""
    from sqlalchemy import create_engine

    from ..db.models.catalog import ScanRun
    from ..ingest.auto_import import run_auto_import

    bg_engine = create_engine(db_url)
    try:
        # Check if cancelled before starting.
        with get_session(bg_engine) as session:
            row = session.get(ScanRun, scan_run_id)
            if row is None or row.state == "cancelled":
                return

        def progress_cb(scanned: int, imported: int, skipped: int, current: str) -> None:
            with get_session(bg_engine) as session:
                r = session.get(ScanRun, scan_run_id)
                if r is not None and r.state == "running":
                    r.files_scanned = scanned
                    r.files_imported = imported
                    r.files_skipped = skipped
                    r.current_path = current
                    session.commit()

        def cancel_cb() -> bool:
            with get_session(bg_engine) as session:
                r = session.get(ScanRun, scan_run_id)
                if r is not None and r.state == "cancelled":
                    return True
            return False

        run_auto_import(
            scan_run_id=scan_run_id,
            source_root=Path(source_root),
            library_root=Path(library_root),
            db_url=db_url,
            progress_callback=progress_cb,
            cancel_check=cancel_cb,
        )
    finally:
        bg_engine.dispose()


@router.get("/scans/{scan_run_id}", response_model=ScanStatusResponse)
def get_scan(
    scan_run_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> ScanStatusResponse:
    """Get the status of a scan run."""
    from ..db.models.catalog import ScanRun

    with get_session(engine) as session:
        row = session.get(ScanRun, scan_run_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"scan run {scan_run_id} not found")
        return _scan_status_from_row(row)


@router.get("/scans", response_model=list[ScanStatusResponse])
def list_scans(
    engine: Engine = Depends(get_engine_dependency),
) -> list[ScanStatusResponse]:
    """List all scan runs, newest first."""
    from ..db.models.catalog import ScanRun

    with get_session(engine) as session:
        rows = session.scalars(
            select(ScanRun).order_by(ScanRun.id.desc())
        ).all()
        return [_scan_status_from_row(row) for row in rows]


@router.post("/scans/{scan_run_id}/cancel", response_model=ScanStatusResponse)
def cancel_scan(
    scan_run_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> ScanStatusResponse:
    """Cancel a scan run.

    Only scans in the ``pending`` or ``running`` state can be cancelled.
    The background scan thread checks the state and aborts if cancelled.
    """
    from ..db.models.catalog import ScanRun

    with get_session(engine) as session:
        row = session.get(ScanRun, scan_run_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"scan run {scan_run_id} not found")
        if row.state not in ("pending", "running"):
            raise HTTPException(
                status_code=400,
                detail=f"scan {scan_run_id} is in state '{row.state}' and cannot be cancelled",
            )
        row.state = "cancelled"
        row.finished_at = datetime.now(UTC)
        session.commit()
        return _scan_status_from_row(row)


def _scan_status_from_row(row: Any) -> ScanStatusResponse:
    """Build a ScanStatusResponse from a ScanRun row."""
    return ScanStatusResponse(
        scan_run_id=row.id,
        state=row.state,
        music_root=row.music_root,
        file_count=row.file_count,
        files_scanned=row.files_scanned,
        files_imported=row.files_imported,
        files_skipped=row.files_skipped,
        current_path=row.current_path,
        summary=row.summary,
        error=row.error,
        created_at=row.created_at.isoformat(),
        started_at=row.started_at.isoformat() if row.started_at else None,
        finished_at=row.finished_at.isoformat() if row.finished_at else None,
    )


@router.get("/scans/{scan_run_id}/manifest", response_model=dict[str, Any])
def get_manifest(
    scan_run_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Get the full import manifest for a scan run."""
    from ..db.models.catalog import ImportManifest

    with get_session(engine) as session:
        row = session.query(ImportManifest).filter_by(scan_run_id=scan_run_id).first()
        if row is None:
            raise HTTPException(
                status_code=404, detail=f"manifest for scan {scan_run_id} not found"
            )
        manifest: dict[str, Any] = dict(row.manifest) if row.manifest else {}
        return manifest


@router.post("/scans/{scan_run_id}/commit", response_model=CommitResponse)
def post_commit(
    scan_run_id: int,
    request: CommitRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> CommitResponse:
    """Commit the proposed moves from a scan's import manifest.

    With ``dry_run=true`` (default), only computes the plan without moving
    files. With ``dry_run=false``, executes the moves with full journaling
    for recovery/rollback.

    Plan rule 0.1.2: this is the only operation that moves files, and it
    requires explicit user approval (dry_run=false).
    """
    from ..db.models.catalog import ImportManifest, ScanRun

    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(
            status_code=400,
            detail="library root not configured. Set it via PUT /api/v1/settings/music-root.",
        )
    library_root = Path(settings.music_root)

    with get_session(engine) as session:
        run = session.get(ScanRun, scan_run_id)
        if run is None:
            raise HTTPException(status_code=404, detail=f"scan run {scan_run_id} not found")
        if run.state != "completed":
            raise HTTPException(status_code=409, detail=f"scan run is {run.state}, not completed")

        manifest_row = session.query(ImportManifest).filter_by(scan_run_id=scan_run_id).first()
        if manifest_row is None:
            raise HTTPException(
                status_code=404, detail=f"manifest for scan {scan_run_id} not found"
            )

        # The scan source is where files were scanned from (external).
        # The library root is where files should be copied to (canonical).
        scan_source = Path(run.music_root)
        if scan_source.resolve() == library_root.resolve():
            # Scanning the library root itself — reorganise in place.
            result = commit_manifest(manifest_row.manifest, library_root, dry_run=request.dry_run)
        else:
            # Import from external source into the library root.
            result = commit_manifest(
                manifest_row.manifest,
                library_root,
                dry_run=request.dry_run,
                source_root=scan_source,
            )

        # After a successful real commit, index the library into the DB
        # so that the P1 library API can serve browse/search requests.
        if not request.dry_run and not result.errors:
            try:
                index_manifest(engine, manifest_row.manifest)
            except Exception as exc:
                log.warning("library.index_failed", error=str(exc))

        return _commit_result_to_response(scan_run_id, request.dry_run, result)


@router.post("/recover", response_model=RecoverResponse)
def post_recover() -> RecoverResponse:
    """Check the status of an interrupted commit.

    Returns pending, done, and failed moves from the commit journal. The
    user can then retry or roll back.
    """
    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")
    status = recover_commit(Path(settings.music_root))
    return RecoverResponse(**status)


@router.post("/rollback", response_model=RollbackResponse)
def post_rollback() -> RollbackResponse:
    """Roll back the last commit by reversing all completed moves.

    This reads the commit journal and moves every file back to its original
    location. The journal is cleared after a successful rollback.
    """
    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")
    result = rollback_commit(Path(settings.music_root))
    return RollbackResponse(**result)


@router.post("/rebuild", response_model=RebuildResponse)
def post_rebuild(
    engine: Engine = Depends(get_engine_dependency),
) -> RebuildResponse:
    """Rebuild the library database from ``metadata.json`` sidecars.

    This implements the S1 acceptance criterion: "Database can be deleted
    and rebuilt from the library plus sidecars."

    Clears all Artist/Album/Track/AudioFile rows and re-indexes from
    the filesystem. The filesystem remains authoritative.
    """
    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")
    result = rebuild_from_sidecars(engine, Path(settings.music_root))
    return RebuildResponse(status="complete", **result)


# --- Spec-compliant path aliases (compat) -----------------------------------


class _CommitAliasRequest(BaseModel):
    dry_run: bool = True


compat_router = APIRouter(prefix="/api/v1", tags=["compat"])


@compat_router.post("/import/scan")
def alias_import_scan(
    request: dict[str, Any],
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``POST /api/v1/ingest/scan``."""
    from .ingest import ScanRequest, post_scan

    req = ScanRequest(**request)
    return post_scan(req, engine)


@compat_router.get("/import/jobs/{scan_run_id}")
def alias_import_job(
    scan_run_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``GET /api/v1/ingest/scans/{id}``."""
    from .ingest import get_scan

    return get_scan(scan_run_id, engine)


@compat_router.get("/import/jobs")
def alias_import_jobs(
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``GET /api/v1/ingest/scans``."""
    from .ingest import list_scans

    return list_scans(engine)


@compat_router.post("/import/jobs/{scan_run_id}/commit")
def alias_import_commit(
    scan_run_id: int,
    request: _CommitAliasRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``POST /api/v1/ingest/scans/{id}/commit``."""
    from .ingest import CommitRequest, post_commit

    req = CommitRequest(dry_run=request.dry_run)
    return post_commit(scan_run_id, req, engine)
