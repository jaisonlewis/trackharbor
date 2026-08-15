"""Integrity and duplicate-management API endpoints (S9).

GET    /api/v1/integrity/duplicates                  — list duplicate groups
POST   /api/v1/integrity/duplicates/{id}/quarantine  — quarantine a duplicate
POST   /api/v1/integrity/scan                        — run an integrity scan
GET    /api/v1/integrity/report                      — get the last report
POST   /api/v1/integrity/backup                      — export DB + config

No endpoint performs automatic destructive deletion. Quarantine moves a
file out of the canonical library; it is never deleted (S9 acceptance).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from ..analysis.backup import export_config, export_database, export_sidecars
from ..analysis.duplicates import (
    DuplicateGroup,
    find_exact_duplicates,
    find_fingerprint_duplicates,
    quarantine_file,
)
from ..analysis.integrity import IntegrityReport, run_full_audit
from ..config import get_settings
from ..db.session import get_session
from ..logging import get_logger
from .deps import get_engine_dependency

log = get_logger("trackharbor.api.integrity")

router = APIRouter(prefix="/api/v1/integrity", tags=["integrity"])

# Module-level cache of the last integrity report so GET /report can return
# it without re-running the scan. Tests reset this via direct assignment.
_last_report: IntegrityReport | None = None


# --- Response models -------------------------------------------------------


class DuplicateFileSummary(BaseModel):
    audio_file_id: int
    relative_path: str
    canonical_path: str | None = None
    file_hash: str
    codec: str | None = None
    file_size: int
    quality_rank: int
    sample_rate: int | None = None
    bit_depth: int | None = None


class RecommendationSummary(BaseModel):
    keep: int
    reason: str
    demote: list[int] = Field(default_factory=list)


class DuplicateGroupSummary(BaseModel):
    kind: str
    key: str
    count: int
    best_file_id: int | None = None
    files: list[DuplicateFileSummary] = Field(default_factory=list)
    recommendation: RecommendationSummary | None = None


class DuplicatesResponse(BaseModel):
    exact: list[DuplicateGroupSummary] = Field(default_factory=list)
    fingerprint: list[DuplicateGroupSummary] = Field(default_factory=list)
    total_groups: int


class QuarantineResponse(BaseModel):
    audio_file_id: int
    quarantined_path: str
    original_canonical_path: str | None = None


class IntegrityReportResponse(BaseModel):
    ok: bool
    scanned: int
    checksum_mismatches: list[dict[str, Any]] = Field(default_factory=list)
    missing_files: list[dict[str, Any]] = Field(default_factory=list)
    orphaned_snapshots: list[dict[str, Any]] = Field(default_factory=list)


class BackupResponse(BaseModel):
    database_path: str
    config_path: str
    sidecars_path: str | None = None


# --- Helpers ---------------------------------------------------------------


def _group_to_summary(group: DuplicateGroup) -> DuplicateGroupSummary:
    rec: RecommendationSummary | None = None
    if group.recommendation is not None:
        rec = RecommendationSummary(
            keep=group.recommendation.keep,
            reason=group.recommendation.reason,
            demote=list(group.recommendation.demote),
        )
    return DuplicateGroupSummary(
        kind=group.kind,
        key=group.key,
        count=group.count,
        best_file_id=group.best_file_id,
        files=[
            DuplicateFileSummary(
                audio_file_id=f.audio_file_id,
                relative_path=f.relative_path,
                canonical_path=f.canonical_path,
                file_hash=f.file_hash,
                codec=f.codec,
                file_size=f.file_size,
                quality_rank=f.quality_rank,
                sample_rate=f.sample_rate,
                bit_depth=f.bit_depth,
            )
            for f in group.files
        ],
        recommendation=rec,
    )


def _resolve_music_root(requested: str | None) -> Path:
    if requested:
        root = Path(requested)
    else:
        settings = get_settings()
        if settings.music_root is None:
            raise HTTPException(
                status_code=400,
                detail="music_root not configured. Set TRACKHARBOR_MUSIC_ROOT or provide music_root.",
            )
        root = Path(settings.music_root)
    if not root.is_dir():
        raise HTTPException(status_code=404, detail=f"music_root is not a directory: {root}")
    return root


# --- Endpoints -------------------------------------------------------------


@router.get("/duplicates", response_model=DuplicatesResponse)
def get_duplicates(
    kind: str | None = Query(default=None, description="Filter: exact | fingerprint"),
    engine: Engine = Depends(get_engine_dependency),
) -> DuplicatesResponse:
    """List duplicate groups.

    ``kind=exact`` returns only exact (same-hash) duplicates; ``kind=fingerprint``
    returns only same-recording/different-codec groups. Omitting ``kind``
    returns both.
    """
    exact = find_exact_duplicates(engine) if kind in (None, "exact") else []
    fingerprint = find_fingerprint_duplicates(engine) if kind in (None, "fingerprint") else []
    return DuplicatesResponse(
        exact=[_group_to_summary(g) for g in exact],
        fingerprint=[_group_to_summary(g) for g in fingerprint],
        total_groups=len(exact) + len(fingerprint),
    )


@router.post("/duplicates/{audio_file_id}/quarantine", response_model=QuarantineResponse)
def post_quarantine(
    audio_file_id: int,
    music_root: str | None = Query(default=None),
    engine: Engine = Depends(get_engine_dependency),
) -> QuarantineResponse:
    """Quarantine a duplicate audio file.

    Moves the file out of the canonical library into a quarantine directory
    (a sibling of ``music_root``). The file is **never deleted** (S9
    acceptance: no automatic destructive deletion). The DB row's
    ``canonical_path`` preserves the original location for auditability.
    """
    root = _resolve_music_root(music_root)
    from ..db.models.catalog import AudioFile

    with get_session(engine) as session:
        row = session.get(AudioFile, audio_file_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"audio_file {audio_file_id} not found")
        original_canonical = row.canonical_path or row.relative_path

    try:
        dest = quarantine_file(engine, audio_file_id, root)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return QuarantineResponse(
        audio_file_id=audio_file_id,
        quarantined_path=str(dest),
        original_canonical_path=original_canonical,
    )


@router.post("/scan", response_model=IntegrityReportResponse)
def post_scan(
    music_root: str | None = Query(default=None),
    engine: Engine = Depends(get_engine_dependency),
) -> IntegrityReportResponse:
    """Run a full integrity scan (checksums, missing files, metadata history)."""
    global _last_report
    root = _resolve_music_root(music_root)
    report = run_full_audit(engine, root)
    _last_report = report
    return IntegrityReportResponse(**report.to_dict())


@router.get("/report", response_model=IntegrityReportResponse)
def get_report(
    music_root: str | None = Query(default=None),
    engine: Engine = Depends(get_engine_dependency),
) -> IntegrityReportResponse:
    """Get the latest integrity report.

    If no scan has been run yet in this process, runs one now.
    """
    global _last_report
    if _last_report is None:
        root = _resolve_music_root(music_root)
        _last_report = run_full_audit(engine, root)
    return IntegrityReportResponse(**_last_report.to_dict())


@router.post("/backup", response_model=BackupResponse)
def post_backup(
    output_dir: str | None = Query(
        default=None, description="Directory for backup files. Defaults to derived_data_root."
    ),
    engine: Engine = Depends(get_engine_dependency),
) -> BackupResponse:
    """Export the database, configuration, and sidecar state to backup files."""
    settings = get_settings()
    out_dir = Path(output_dir) if output_dir else settings.derived_data_root
    out_dir.mkdir(parents=True, exist_ok=True)
    db_path = export_database(engine, out_dir / "trackharbor-backup.db")
    cfg_path = export_config(out_dir / "trackharbor-backup-config.json", settings=settings)

    # Export sidecar state (lyrics, artwork, metadata, history).
    sidecar_path: str | None = None
    if settings.music_root and Path(settings.music_root).is_dir():
        sc_path = export_sidecars(Path(settings.music_root), out_dir / "trackharbor-sidecars.tar.gz")
        sidecar_path = str(sc_path)

    return BackupResponse(
        database_path=str(db_path),
        config_path=str(cfg_path),
        sidecars_path=sidecar_path,
    )


# --- Spec-compliant path aliases (compat) -----------------------------------


compat_router = APIRouter(prefix="/api/v1", tags=["compat"])


@compat_router.post("/library/verify")
def alias_library_verify(
    music_root: str | None = Query(default=None),
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``POST /api/v1/integrity/scan``."""
    from .integrity import post_scan

    return post_scan(music_root=music_root, engine=engine)
