"""Metadata API endpoints (S2).

POST   /api/v1/metadata/match          — match a single audio file
GET    /api/v1/metadata/reviews         — list pending reviews
GET    /api/v1/metadata/reviews/{id}    — get a review with candidates
POST   /api/v1/metadata/reviews/{id}/approve — approve a candidate
POST   /api/v1/metadata/reviews/{id}/reject  — reject all candidates
POST   /api/v1/metadata/rollback/{snapshot_id} — roll back a correction
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from ..db.session import get_session
from ..ingest.scanner import ScannedFile
from ..logging import get_logger
from ..metadata.correction import apply_correction, build_correction, rollback_correction
from ..metadata.matcher import match_file
from ..metadata.review import approve_review, create_review, list_pending_reviews, reject_review
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/metadata", tags=["metadata"])
log = get_logger("trackharbor.api.metadata")


# --- Request / response models --------------------------------------------


class MatchRequest(BaseModel):
    """Request body for POST /api/v1/metadata/match."""

    audio_file_id: int = Field(..., description="ID of the audio file to match")
    use_fingerprint: bool = Field(
        default=True, description="Try fingerprint matching if fpcalc is available"
    )
    use_musicbrainz: bool = Field(default=True, description="Search MusicBrainz by tags")


class MatchCandidateResponse(BaseModel):
    """A single match candidate."""

    source: str
    confidence: float
    proposed_metadata: dict[str, Any]
    auto_apply: bool
    needs_review: bool


class MatchResponse(BaseModel):
    """Response from POST /api/v1/metadata/match."""

    audio_file_id: int
    candidates: list[MatchCandidateResponse]
    auto_applied: bool = False
    review_id: int | None = None
    snapshot_id: int | None = None


class ReviewCandidateResponse(BaseModel):
    """A candidate in a review."""

    candidate_id: int
    source: str
    confidence: float
    proposed_metadata: dict[str, Any]


class ReviewResponse(BaseModel):
    """A single review entry."""

    review_id: int
    audio_file_id: int
    relative_path: str | None = None
    state: str
    created_at: str
    candidates: list[ReviewCandidateResponse] = Field(default_factory=list)


class ApproveRequest(BaseModel):
    """Request body for approving a review."""

    candidate_id: int
    note: str | None = None


class RejectRequest(BaseModel):
    """Request body for rejecting a review."""

    note: str | None = None


class RollbackResponse(BaseModel):
    """Response from rolling back a correction."""

    snapshot_id: int
    rolled_back: bool = True


class FieldLockRequest(BaseModel):
    """Request body for lock/unlock metadata field endpoints."""

    field: str = Field(..., description="metadata field to lock/unlock")


class FieldLockResponse(BaseModel):
    """Response from lock/unlock metadata field endpoints."""

    entity_type: str
    entity_id: int
    field: str
    locked: bool
    updated_count: int


class UndoRevisionResponse(BaseModel):
    """Response from undoing a metadata revision."""

    revision_id: int
    reversed: bool
    restored: dict[str, Any] = Field(default_factory=dict)


# --- Endpoints -------------------------------------------------------------


@router.post("/match", response_model=MatchResponse)
def post_match(
    request: MatchRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> MatchResponse:
    """Match a single audio file against metadata sources.

    Runs the matching hierarchy: fingerprint → MusicBrainz → existing tags
    → filename. High-confidence matches are auto-applied; ambiguous matches
    go to the review queue.
    """
    from ..db.models.catalog import AudioFile
    from ..metadata.fingerprint import generate_fingerprint, is_available

    with get_session(engine) as session:
        audio_file = session.get(AudioFile, request.audio_file_id)
        if audio_file is None:
            raise HTTPException(
                status_code=404, detail=f"audio_file {request.audio_file_id} not found"
            )

        # Build a ScannedFile-like object from the DB record.
        from pathlib import Path

        from ..config import get_settings

        settings = get_settings()
        rel = audio_file.canonical_path or audio_file.relative_path
        full_path = (
            Path(settings.music_root or ".") / rel
            if settings.music_root
            else Path(rel)
        )

        scanned = ScannedFile(
            relative_path=rel,
            absolute_path=str(full_path),
            file_hash=audio_file.file_hash,
            file_size=audio_file.file_size,
            codec=audio_file.codec,
            sample_rate=audio_file.sample_rate,
            bit_rate=audio_file.bit_rate,
            channels=audio_file.channels,
            bit_depth=audio_file.bit_depth,
            duration=None,
            tags=audio_file.tags,
            has_embedded_artwork=audio_file.has_embedded_artwork,
            format=None,
        )

    # Run matching.
    fp = None
    acoustid_results: list[Any] = []
    if request.use_fingerprint and is_available():
        try:
            fp = generate_fingerprint(full_path)
            if fp:
                # Store the fingerprint in the DB (plan §15.1: Fingerprint model).
                from ..db.models.enrichment import Fingerprint as FingerprintModel

                with get_session(engine) as session:
                    existing = (
                        session.query(FingerprintModel)
                        .filter_by(audio_file_id=request.audio_file_id)
                        .first()
                    )
                    if existing is None:
                        session.add(
                            FingerprintModel(
                                audio_file_id=request.audio_file_id,
                                version=2,
                                fingerprint=fp.fingerprint,
                                duration=fp.duration,
                            )
                        )
                        session.commit()

                from ..metadata.acoustid import lookup

                # AcoustID requires an API key; skip if not configured.
                api_key = settings.__dict__.get("acoustid_api_key", "")
                if api_key:
                    acoustid_results = lookup(fp.fingerprint, fp.duration, api_key)
        except Exception as exc:
            log.warning("match.fingerprint_error", error=str(exc))

    musicbrainz_results: list[Any] = []
    if request.use_musicbrainz and scanned.tags.get("artist") and scanned.tags.get("title"):
        try:
            from ..metadata.musicbrainz import search_recordings

            musicbrainz_results = search_recordings(
                scanned.tags["title"],
                artist=scanned.tags.get("artist"),
                release=scanned.tags.get("album"),
            )
        except Exception as exc:
            log.warning("match.musicbrainz_error", error=str(exc))

    candidates = match_file(scanned, fp, acoustid_results, musicbrainz_results)

    if not candidates:
        return MatchResponse(audio_file_id=request.audio_file_id, candidates=[])

    # Store metadata assertions with provenance (plan §6.3, §15.1).
    from ..db.models.enrichment import MetadataAssertion

    with get_session(engine) as session:
        for c in candidates:
            for field_name, field_value in c.proposed_metadata.items():
                # Check if a locked assertion already exists for this field.
                existing_locked = (
                    session.query(MetadataAssertion)
                    .filter_by(
                        entity_type="audio_file",
                        entity_id=request.audio_file_id,
                        field=field_name,
                        locked=True,
                    )
                    .first()
                )
                if existing_locked:
                    continue  # Don't overwrite locked fields (plan §6.4).
                session.add(
                    MetadataAssertion(
                        entity_type="audio_file",
                        entity_id=request.audio_file_id,
                        field=field_name,
                        value=field_value,
                        sources=[c.source, *list(c.provenance.values())],
                        confidence=c.confidence,
                        previous_value=scanned.tags.get(field_name),
                        user_override=False,
                        locked=False,
                    )
                )
        session.commit()

    # Convert to response.
    candidate_responses = [
        MatchCandidateResponse(
            source=c.source,
            confidence=c.confidence,
            proposed_metadata=c.proposed_metadata,
            auto_apply=c.auto_apply,
            needs_review=c.needs_review,
        )
        for c in candidates
    ]

    best = candidates[0]
    if best.auto_apply:
        # Auto-apply the best candidate.
        correction = build_correction(request.audio_file_id, scanned, best)
        from ..config import get_settings as _get_settings

        _music_root = _get_settings().music_root
        snapshot_id = apply_correction(engine, correction, music_root=_music_root)
        return MatchResponse(
            audio_file_id=request.audio_file_id,
            candidates=candidate_responses,
            auto_applied=True,
            snapshot_id=snapshot_id,
        )
    elif best.needs_review:
        # Send to review queue.
        review_id = create_review(engine, request.audio_file_id, candidates)
        return MatchResponse(
            audio_file_id=request.audio_file_id,
            candidates=candidate_responses,
            auto_applied=False,
            review_id=review_id,
        )
    else:
        return MatchResponse(
            audio_file_id=request.audio_file_id,
            candidates=candidate_responses,
            auto_applied=False,
        )


@router.get("/reviews", response_model=list[ReviewResponse])
def get_reviews(
    engine: Engine = Depends(get_engine_dependency),
) -> list[ReviewResponse]:
    """List all pending metadata reviews."""
    pending = list_pending_reviews(engine)
    return [
        ReviewResponse(
            review_id=r["review_id"],
            audio_file_id=r["audio_file_id"],
            relative_path=r.get("relative_path"),
            state=r["state"],
            created_at=r["created_at"],
            candidates=[
                ReviewCandidateResponse(
                    candidate_id=c["candidate_id"],
                    source=c["source"],
                    confidence=c["confidence"],
                    proposed_metadata=c["proposed_metadata"],
                )
                for c in r.get("candidates", [])
            ],
        )
        for r in pending
    ]


@router.post("/reviews/{review_id}/approve", response_model=dict[str, Any])
def post_approve(
    review_id: int,
    request: ApproveRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Approve a review by selecting a candidate."""
    try:
        approve_review(engine, review_id, request.candidate_id, request.note)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"review_id": review_id, "state": "approved", "candidate_id": request.candidate_id}


@router.post("/reviews/{review_id}/reject", response_model=dict[str, Any])
def post_reject(
    review_id: int,
    request: RejectRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Reject a review, keeping the original tags."""
    try:
        reject_review(engine, review_id, request.note)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"review_id": review_id, "state": "rejected"}


@router.post("/rollback/{snapshot_id}", response_model=RollbackResponse)
def post_rollback(
    snapshot_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> RollbackResponse:
    """Roll back a metadata correction by restoring original tags."""
    from ..config import get_settings as _get_settings

    _music_root = _get_settings().music_root
    try:
        rollback_correction(engine, snapshot_id, music_root=_music_root)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return RollbackResponse(snapshot_id=snapshot_id, rolled_back=True)


# --- Field lock / unlock ---------------------------------------------------


_VALID_ENTITIES = {"track", "album", "artist", "audio_file"}


@router.post("/{entity}/{entity_id}/lock", response_model=FieldLockResponse)
def post_lock_field(
    entity: str,
    entity_id: int,
    request: FieldLockRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> FieldLockResponse:
    """Lock a metadata field for an entity.

    Sets ``MetadataAssertion.locked = True`` for all assertions matching
    the entity type, entity ID, and field (plan §6.4: per-field locks).
    """
    from ..db.models.enrichment import MetadataAssertion

    if entity not in _VALID_ENTITIES:
        raise HTTPException(
            status_code=400,
            detail=f"invalid entity: {entity}. must be one of {sorted(_VALID_ENTITIES)}",
        )

    with get_session(engine) as session:
        assertions = (
            session.query(MetadataAssertion)
            .filter_by(entity_type=entity, entity_id=entity_id, field=request.field)
            .all()
        )
        for a in assertions:
            a.locked = True
        return FieldLockResponse(
            entity_type=entity,
            entity_id=entity_id,
            field=request.field,
            locked=True,
            updated_count=len(assertions),
        )


@router.post("/{entity}/{entity_id}/unlock", response_model=FieldLockResponse)
def post_unlock_field(
    entity: str,
    entity_id: int,
    request: FieldLockRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> FieldLockResponse:
    """Unlock a metadata field for an entity.

    Sets ``MetadataAssertion.locked = False`` for all assertions matching
    the entity type, entity ID, and field.
    """
    from ..db.models.enrichment import MetadataAssertion

    if entity not in _VALID_ENTITIES:
        raise HTTPException(
            status_code=400,
            detail=f"invalid entity: {entity}. must be one of {sorted(_VALID_ENTITIES)}",
        )

    with get_session(engine) as session:
        assertions = (
            session.query(MetadataAssertion)
            .filter_by(entity_type=entity, entity_id=entity_id, field=request.field)
            .all()
        )
        for a in assertions:
            a.locked = False
        return FieldLockResponse(
            entity_type=entity,
            entity_id=entity_id,
            field=request.field,
            locked=False,
            updated_count=len(assertions),
        )


# --- Metadata revision undo ------------------------------------------------


@router.post("/{entity}/{entity_id}/undo", response_model=UndoRevisionResponse)
def post_undo_revision(
    entity: str,
    entity_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> UndoRevisionResponse:
    """Undo the last metadata revision for an entity.

    Finds the latest non-reversed :class:`MetadataRevision` for the entity,
    restores the ``before`` state, and marks the revision as reversed.
    """
    from ..db.models.enrichment import MetadataAssertion, MetadataRevision

    if entity not in _VALID_ENTITIES:
        raise HTTPException(
            status_code=400,
            detail=f"invalid entity: {entity}. must be one of {sorted(_VALID_ENTITIES)}",
        )

    with get_session(engine) as session:
        revision = (
            session.query(MetadataRevision)
            .filter(
                MetadataRevision.entity_type == entity,
                MetadataRevision.entity_id == entity_id,
                MetadataRevision.reversed.is_(False),
            )
            .order_by(MetadataRevision.created_at.desc())
            .first()
        )
        if revision is None:
            raise HTTPException(
                status_code=404,
                detail=f"no reversible revision for {entity} {entity_id}",
            )

        # Restore the 'before' state onto matching assertions.
        before = revision.before or {}
        for field_name, field_value in before.items():
            existing = (
                session.query(MetadataAssertion)
                .filter_by(entity_type=entity, entity_id=entity_id, field=field_name)
                .all()
            )
            for a in existing:
                a.value = field_value

        revision.reversed = True
        return UndoRevisionResponse(
            revision_id=revision.id,
            reversed=True,
            restored=before,
        )


# --- Content identity (S10) ------------------------------------------------


class ContentIdentityResponse(BaseModel):
    """Response from content identity computation."""

    audio_file_id: int
    fingerprint: str | None = None
    content_identity: str | None = None
    duration: float | None = None
    duplicates: list[int] = Field(default_factory=list)
    error: str | None = None


@router.post("/content-identity/{audio_file_id}", response_model=ContentIdentityResponse)
def compute_content_identity_endpoint(
    audio_file_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> ContentIdentityResponse:
    """Compute and store content identity for an audio file (S10).

    Generates a Chromaprint fingerprint, computes a content identity hash,
    stores both on the AudioFile record, and returns any duplicate audio
    file IDs that share the same content identity (same recording, different
    format/encoding).
    """
    from pathlib import Path as _Path

    from ..config import get_settings as _get_settings
    from ..db.models.catalog import AudioFile
    from ..metadata.chromaprint_adapter import (
        ChromaprintFingerprintProvider,
        compute_content_identity,
    )

    settings = _get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    with get_session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        if af is None:
            raise HTTPException(status_code=404, detail=f"audio_file {audio_file_id} not found")

        audio_path = _Path(settings.music_root) / (af.canonical_path or af.relative_path)

    provider = ChromaprintFingerprintProvider()
    if not provider.is_available():
        return ContentIdentityResponse(
            audio_file_id=audio_file_id,
            error="fpcalc not installed; cannot compute fingerprint",
        )

    result = provider.fingerprint(audio_path)
    if result is None:
        return ContentIdentityResponse(
            audio_file_id=audio_file_id,
            error="fingerprint generation failed",
        )

    identity = compute_content_identity(result.fingerprint, result.duration)

    # Store on the AudioFile record.
    with get_session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        if af is not None:
            af.fingerprint = result.fingerprint
            af.content_identity = identity
            session.commit()

        # Find duplicates by content identity.
        duplicates = [
            row.id
            for row in session.query(AudioFile.id)
            .filter(
                AudioFile.content_identity == identity,
                AudioFile.id != audio_file_id,
            )
            .all()
        ]

    return ContentIdentityResponse(
        audio_file_id=audio_file_id,
        fingerprint=result.fingerprint,
        content_identity=identity,
        duration=result.duration,
        duplicates=duplicates,
    )


# --- Spec-compliant path aliases (compat) -----------------------------------


class _ResolveRequest(BaseModel):
    candidate_id: int
    action: str = "approve"  # "approve" or "reject"


compat_router = APIRouter(prefix="/api/v1", tags=["compat"])


@compat_router.get("/review")
def alias_review_list(
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``GET /api/v1/metadata/reviews``."""
    from .metadata import get_reviews

    return get_reviews(engine)


@compat_router.post("/review/{review_id}/resolve")
def alias_review_resolve(
    review_id: int,
    request: _ResolveRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``POST /api/v1/metadata/reviews/{id}/approve`` or ``/reject``."""
    from .metadata import ApproveRequest, RejectRequest, post_approve, post_reject

    if request.action == "reject":
        return post_reject(review_id, RejectRequest(), engine)
    return post_approve(
        review_id, ApproveRequest(candidate_id=request.candidate_id), engine
    )

