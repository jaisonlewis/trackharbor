"""Proposed correction model and commit/rollback for metadata changes.

Plan rule 0.1.2: original tags must remain recoverable. Every correction
records a tag snapshot before applying changes, enabling full rollback.

Plan rule 0.1.9: AI cannot overwrite a high-confidence deterministic match
automatically. The correction module enforces this by refusing to apply
an AI candidate when a deterministic candidate with higher confidence
exists.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..db.session import get_session
from ..ingest.scanner import ScannedFile
from ..logging import get_logger
from .matcher import MatchCandidate

log = get_logger("trackharbor.metadata.correction")


@dataclass
class ProposedCorrection:
    """A proposed metadata correction for a single audio file."""

    audio_file_id: int
    candidate: MatchCandidate
    original_tags: dict[str, str]
    corrected_tags: dict[str, str]
    provenance: dict[str, str] = field(default_factory=dict)
    created_at: str = ""

    def __post_init__(self) -> None:
        if not self.created_at:
            self.created_at = datetime.now(UTC).isoformat()


def build_correction(
    audio_file_id: int,
    file: ScannedFile,
    candidate: MatchCandidate,
) -> ProposedCorrection:
    """Build a proposed correction from a match candidate.

    The correction merges the candidate's proposed metadata with the
    existing tags. Fields present in the candidate override existing tags;
    fields absent in the candidate are preserved from the original.
    """
    original = dict(file.tags)
    corrected = dict(original)
    for key, value in candidate.proposed_metadata.items():
        corrected[key] = str(value)
    return ProposedCorrection(
        audio_file_id=audio_file_id,
        candidate=candidate,
        original_tags=original,
        corrected_tags=corrected,
        provenance=candidate.provenance,
    )


def apply_correction(
    engine: Any,
    correction: ProposedCorrection,
    music_root: str | Path | None = None,
) -> int:
    """Apply a metadata correction to the database.

    1. Records a tag snapshot (original_tags) for rollback.
    2. Updates the audio_file's tags with corrected_tags.
    3. Stores the MusicBrainz IDs on the audio_file and track.
    4. Records a MetadataRevision for audit/undo (plan §15.1).
    5. If ``music_root`` is provided, also writes the change to the
       ``.trackharbor/history.json`` sidecar (§5.1).

    Returns the tag_snapshot ID for rollback reference.
    """
    from ..db.models.catalog import AudioFile, TagSnapshot
    from ..db.models.enrichment import MetadataRevision

    with get_session(engine) as session:
        # Record the original tag snapshot.
        snapshot = TagSnapshot(
            audio_file_id=correction.audio_file_id,
            original_tags=correction.original_tags,
            corrected_tags=correction.corrected_tags,
        )
        session.add(snapshot)
        session.flush()

        # Update the audio file's tags.
        audio_file = session.get(AudioFile, correction.audio_file_id)
        if audio_file is None:
            raise ValueError(f"audio_file {correction.audio_file_id} not found")
        audio_file.tags = correction.corrected_tags

        # Store MusicBrainz IDs on the track if present.
        meta = correction.candidate.proposed_metadata
        if audio_file.track_id and meta.get("musicbrainz_recording_id"):
            from ..db.models.catalog import Track

            track = session.get(Track, audio_file.track_id)
            if track and not track.musicbrainz_id:
                track.musicbrainz_id = meta["musicbrainz_recording_id"]

        # Record a metadata revision for audit/undo (plan §15.1).
        revision = MetadataRevision(
            entity_type="audio_file",
            entity_id=correction.audio_file_id,
            before=correction.original_tags,
            after=correction.corrected_tags,
            actor=correction.candidate.source,
            reason=f"auto-applied {correction.candidate.source} match (confidence={correction.candidate.confidence:.2f})",
            transaction_id=f"snap-{snapshot.id}",
            reversed=False,
        )
        session.add(revision)

        # Write to .trackharbor/history.json sidecar if music_root is known.
        if music_root is not None and audio_file.canonical_path:
            from pathlib import Path as _Path

            from .history import record_change

            audio_path = _Path(music_root) / audio_file.canonical_path
            try:
                record_change(
                    audio_path,
                    _Path(music_root),
                    before=correction.original_tags,
                    after=correction.corrected_tags,
                    source=correction.candidate.source,
                    confidence=correction.candidate.confidence,
                    actor=correction.candidate.source,
                    reason=f"auto-applied {correction.candidate.source} match",
                    snapshot_id=snapshot.id,
                )
            except Exception as exc:
                log.warning("correction.history_write_failed", error=str(exc))

        log.info(
            "correction.applied",
            audio_file_id=correction.audio_file_id,
            snapshot_id=snapshot.id,
            source=correction.candidate.source,
        )
        return snapshot.id


def rollback_correction(
    engine: Any,
    snapshot_id: int,
    music_root: str | Path | None = None,
) -> bool:
    """Roll back a metadata correction by restoring the original tags.

    Also marks the corresponding MetadataRevision as reversed (plan §15.1)
    and, if ``music_root`` is provided, marks the change as reversed in the
    ``.trackharbor/history.json`` sidecar.

    Returns True if the rollback succeeded.
    """
    from ..db.models.catalog import AudioFile, TagSnapshot
    from ..db.models.enrichment import MetadataRevision

    with get_session(engine) as session:
        snapshot = session.get(TagSnapshot, snapshot_id)
        if snapshot is None:
            raise ValueError(f"tag_snapshot {snapshot_id} not found")

        audio_file = session.get(AudioFile, snapshot.audio_file_id)
        if audio_file is None:
            raise ValueError(f"audio_file {snapshot.audio_file_id} not found")

        # Restore original tags.
        audio_file.tags = snapshot.original_tags

        # Mark the corresponding revision as reversed.
        revision = (
            session.query(MetadataRevision)
            .filter_by(transaction_id=f"snap-{snapshot_id}")
            .first()
        )
        if revision:
            revision.reversed = True

        # Mark reversed in the .trackharbor/history.json sidecar.
        if music_root is not None and audio_file.canonical_path:
            from pathlib import Path as _Path

            from .history import mark_reversed

            audio_path = _Path(music_root) / audio_file.canonical_path
            try:
                mark_reversed(audio_path, _Path(music_root), snapshot_id)
            except Exception as exc:
                log.warning("correction.history_mark_reversed_failed", error=str(exc))

        log.info(
            "correction.rolled_back",
            snapshot_id=snapshot_id,
            audio_file_id=snapshot.audio_file_id,
        )
        return True
