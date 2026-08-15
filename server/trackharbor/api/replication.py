"""Replication API endpoints (Phase 12, §13.7).

POST   /api/v1/replication/manifest          — build a manifest from the local library
POST   /api/v1/replication/conflicts          — detect conflicts against a target
POST   /api/v1/replication/transfer           — transfer files to a target
GET    /api/v1/replication/backends           — list available backends
POST   /api/v1/replication/select-source      — select best source for files
GET    /api/v1/replication/manifests          — list stored manifests
GET    /api/v1/replication/manifests/{id}     — get a stored manifest
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/replication", tags=["replication"])


# --- Request/Response models ---


class BuildManifestRequest(BaseModel):
    """Request to build a replication manifest."""

    target_host_id: str = Field(..., description="Server ID of the target host")
    backend: str = Field(default="local-copy", description="Replication backend to use")


class ManifestFileEntry(BaseModel):
    """A single file entry in a manifest."""

    path: str
    sha256: str
    size: int
    mtime: float


class ManifestResponse(BaseModel):
    """Response containing a built manifest."""

    manifest_id: str
    source_host_id: str
    target_host_id: str
    files: list[ManifestFileEntry] = Field(default_factory=list)
    created_at: str
    file_count: int


class DetectConflictsRequest(BaseModel):
    """Request to detect conflicts."""

    manifest_id: str | None = Field(default=None, description="Stored manifest ID")
    target_root: str = Field(..., description="Target library root to check against")


class ConflictEntry(BaseModel):
    """A single conflict entry."""

    path: str
    conflict_type: str  # "missing", "modified", "extra"
    manifest_hash: str | None = None
    target_hash: str | None = None


class ConflictsResponse(BaseModel):
    """Response containing detected conflicts."""

    total: int
    missing: int
    modified: int
    extra: int
    conflicts: list[ConflictEntry] = Field(default_factory=list)


class TransferRequest(BaseModel):
    """Request to transfer files."""

    backend: str = Field(default="local-copy", description="Replication backend to use")
    target_root: str = Field(..., description="Target library root")
    source_root: str | None = Field(default=None, description="Source root (for local-copy)")
    remote_host: str | None = Field(default=None, description="Remote host (for rsync/sftp)")
    remote_user: str | None = Field(default=None, description="Remote user (for rsync/sftp)")
    s3_bucket: str | None = Field(default=None, description="S3 bucket (for s3 backend)")


class TransferResponse(BaseModel):
    """Response from a transfer operation."""

    success: bool
    files_transferred: int = 0
    files_skipped: int = 0
    errors: list[str] = Field(default_factory=list)


class BackendInfo(BaseModel):
    """Info about a replication backend."""

    name: str
    available: bool


class BackendsResponse(BaseModel):
    """Response listing available backends."""

    backends: list[BackendInfo]


class SourceCandidateModel(BaseModel):
    """A candidate source for replication."""

    host_id: str
    latency_ms: float = 0.0
    bandwidth_mbps: float = 0.0
    available: bool = True
    priority: int = 0


class SelectSourceRequest(BaseModel):
    """Request to select best sources for files."""

    file_paths: list[str] = Field(default_factory=list)
    sources: dict[str, list[SourceCandidateModel]] = Field(default_factory=dict)


class SelectSourceResponse(BaseModel):
    """Response with selected sources."""

    selections: dict[str, str | None] = Field(default_factory=dict)


class StoredManifestSummary(BaseModel):
    """Summary of a stored manifest."""

    id: int
    content_identity: str
    remote_server_id: str
    version: int
    state: str
    file_count: int
    conflict_count: int
    created_at: str


# --- Endpoints ---


@router.post("/manifest", response_model=ManifestResponse)
def build_manifest_endpoint(
    request: BuildManifestRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> ManifestResponse:
    """Build a replication manifest from the local library."""
    from ..config import get_settings
    from ..replication.backends import build_manifest, get_backend

    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    music_root = Path(settings.music_root)
    source_host_id = settings.server_id or "local"

    backend = get_backend(request.backend)
    if backend is None:
        # If no registered backend, use the standalone build_manifest function.
        manifest = build_manifest(source_host_id, request.target_host_id, music_root)
    else:
        manifest = backend.build_manifest(source_host_id, request.target_host_id, music_root)

    # Store the manifest in the database.
    from ..db.models.federation import ReplicationManifest as ManifestModel

    content_identity = manifest.manifest_id
    with _get_session(engine) as session:
        # Determine next version.
        existing = (
            session.query(ManifestModel)
            .filter_by(content_identity=content_identity, remote_server_id=request.target_host_id)
            .order_by(ManifestModel.version.desc())
            .first()
        )
        next_version = (existing.version + 1) if existing else 1

        model = ManifestModel(
            content_identity=content_identity,
            remote_server_id=request.target_host_id,
            version=next_version,
            entries=manifest.files,
            conflicts=[],
            state="built",
        )
        session.add(model)
        session.commit()
        session.refresh(model)

    return ManifestResponse(
        manifest_id=manifest.manifest_id,
        source_host_id=manifest.source_host_id,
        target_host_id=manifest.target_host_id,
        files=[ManifestFileEntry(**f) for f in manifest.files],
        created_at=manifest.created_at,
        file_count=len(manifest.files),
    )


@router.post("/conflicts", response_model=ConflictsResponse)
def detect_conflicts_endpoint(
    request: DetectConflictsRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> ConflictsResponse:
    """Detect conflicts between a manifest and a target library root."""
    from ..providers.replication import ReplicationManifest
    from ..replication.backends import detect_conflicts

    target_root = Path(request.target_root)

    # Load manifest from DB or build from source.
    if request.manifest_id:
        from ..db.models.federation import ReplicationManifest as ManifestModel

        with _get_session(engine) as session:
            model = (
                session.query(ManifestModel)
                .filter_by(content_identity=request.manifest_id)
                .order_by(ManifestModel.version.desc())
                .first()
            )
            if model is None:
                raise HTTPException(status_code=404, detail="manifest not found")

            manifest = ReplicationManifest(
                source_host_id="local",
                target_host_id=model.remote_server_id,
                files=model.entries or [],
                created_at=model.created_at.isoformat() if model.created_at else "",
                manifest_id=model.content_identity,
            )
    else:
        raise HTTPException(status_code=400, detail="manifest_id is required")

    conflicts = detect_conflicts(manifest, target_root)

    # Update stored manifest with conflicts.
    with _get_session(engine) as session:
        model = (
            session.query(ManifestModel)
            .filter_by(content_identity=request.manifest_id)
            .order_by(ManifestModel.version.desc())
            .first()
        )
        if model is not None:
            model.conflicts = conflicts
            model.state = "conflicts_detected"
            session.commit()

    return ConflictsResponse(
        total=len(conflicts),
        missing=sum(1 for c in conflicts if c["conflict_type"] == "missing"),
        modified=sum(1 for c in conflicts if c["conflict_type"] == "modified"),
        extra=sum(1 for c in conflicts if c["conflict_type"] == "extra"),
        conflicts=[ConflictEntry(**c) for c in conflicts],
    )


@router.post("/transfer", response_model=TransferResponse)
def transfer_endpoint(
    request: TransferRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> TransferResponse:
    """Transfer files to a target using the specified backend."""
    from ..config import get_settings
    from ..providers.replication import ReplicationBackend
    from ..replication.backends import (
        LocalCopyBackend,
        RsyncBackend,
        S3Backend,
        SftpBackend,
        build_manifest,
    )

    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    music_root = Path(settings.music_root)
    source_host_id = settings.server_id or "local"
    target_root = Path(request.target_root)

    # Build manifest.
    manifest = build_manifest(source_host_id, "target", music_root)

    # Select backend.
    backend: ReplicationBackend
    if request.backend == "local-copy":
        backend = LocalCopyBackend()
        # Set source root for local copy.
        manifest._source_root = music_root  # type: ignore[attr-defined]
    elif request.backend == "rsync":
        backend = RsyncBackend(
            remote_host=request.remote_host,
            remote_user=request.remote_user,
        )
        backend._source_root = music_root
    elif request.backend == "sftp":
        if not request.remote_host:
            raise HTTPException(status_code=400, detail="remote_host required for sftp")
        backend = SftpBackend(
            remote_host=request.remote_host,
            remote_user=request.remote_user,
        )
        backend._source_root = music_root
    elif request.backend == "s3":
        if not request.s3_bucket:
            raise HTTPException(status_code=400, detail="s3_bucket required for s3")
        backend = S3Backend(bucket=request.s3_bucket)
        backend._source_root = music_root
    else:
        raise HTTPException(status_code=400, detail=f"unknown backend: {request.backend}")

    result = backend.transfer(manifest, target_root)

    return TransferResponse(
        success=result.success,
        files_transferred=result.files_transferred,
        files_skipped=result.files_skipped,
        errors=result.errors,
    )


@router.get("/backends", response_model=BackendsResponse)
def list_backends_endpoint() -> BackendsResponse:
    """List available replication backends."""
    from ..replication.backends import (
        LocalCopyBackend,
        RsyncBackend,
        S3Backend,
        SftpBackend,
    )

    backends = [
        LocalCopyBackend(),
        RsyncBackend(),
        SftpBackend(remote_host=""),
        S3Backend(bucket=""),
    ]

    return BackendsResponse(
        backends=[
            BackendInfo(
                name=b.name,
                available=b.is_available() if hasattr(b, "is_available") else True,
            )
            for b in backends
        ]
    )


@router.post("/select-source", response_model=SelectSourceResponse)
def select_source_endpoint(request: SelectSourceRequest) -> SelectSourceResponse:
    """Select the best source for each file from multiple candidates."""
    from ..replication.backends import SourceCandidate, select_sources_for_files

    # Convert Pydantic models to dataclasses.
    sources_dc: dict[str, list[SourceCandidate]] = {}
    for path, candidates in request.sources.items():
        sources_dc[path] = [
            SourceCandidate(
                host_id=c.host_id,
                latency_ms=c.latency_ms,
                bandwidth_mbps=c.bandwidth_mbps,
                available=c.available,
                priority=c.priority,
            )
            for c in candidates
        ]

    selections = select_sources_for_files(request.file_paths, sources_dc)

    return SelectSourceResponse(
        selections={path: (sel.host_id if sel else None) for path, sel in selections.items()}
    )


@router.get("/manifests", response_model=list[StoredManifestSummary])
def list_manifests_endpoint(
    engine: Engine = Depends(get_engine_dependency),
) -> list[StoredManifestSummary]:
    """List all stored replication manifests."""
    from ..db.models.federation import ReplicationManifest as ManifestModel

    with _get_session(engine) as session:
        models = (
            session.query(ManifestModel)
            .order_by(ManifestModel.created_at.desc())
            .all()
        )
        return [
            StoredManifestSummary(
                id=m.id,
                content_identity=m.content_identity,
                remote_server_id=m.remote_server_id,
                version=m.version,
                state=m.state,
                file_count=len(m.entries or []),
                conflict_count=len(m.conflicts or []),
                created_at=m.created_at.isoformat() if m.created_at else "",
            )
            for m in models
        ]


@router.get("/manifests/{manifest_id}", response_model=StoredManifestSummary)
def get_manifest_endpoint(
    manifest_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> StoredManifestSummary:
    """Get a specific stored manifest by database ID."""
    from ..db.models.federation import ReplicationManifest as ManifestModel

    with _get_session(engine) as session:
        model = session.get(ManifestModel, manifest_id)
        if model is None:
            raise HTTPException(status_code=404, detail="manifest not found")
        return StoredManifestSummary(
            id=model.id,
            content_identity=model.content_identity,
            remote_server_id=model.remote_server_id,
            version=model.version,
            state=model.state,
            file_count=len(model.entries or []),
            conflict_count=len(model.conflicts or []),
            created_at=model.created_at.isoformat() if model.created_at else "",
        )


# --- Helper ---


def _get_session(engine: Engine) -> Any:
    """Get a SQLAlchemy session context manager."""
    from sqlalchemy.orm import Session

    return Session(engine)
