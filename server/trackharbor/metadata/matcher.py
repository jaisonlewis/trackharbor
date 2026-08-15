"""Candidate release matching and confidence scoring.

Implements the plan S2 matching hierarchy:

    fingerprint / disc identity  (highest confidence)
    → MusicBrainz recording/release
    → existing tags
    → filename/folder
    → optional AI interpretation  (lowest, never auto-applied)

Confidence thresholds:
    - AUTO_MATCH_THRESHOLD (0.85): above this, auto-apply the match.
    - REVIEW_THRESHOLD (0.50): above this, create a review entry.
    - Below REVIEW_THRESHOLD: discard.

Plan rule 0.1.9: AI cannot overwrite a high-confidence deterministic
match automatically.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from typing import Any

from ..ingest.scanner import ScannedFile
from ..logging import get_logger
from .acoustid import AcoustIDResult
from .fingerprint import Fingerprint
from .musicbrainz import MBRecording

log = get_logger("trackharbor.metadata.matcher")

AUTO_MATCH_THRESHOLD = 0.85
REVIEW_THRESHOLD = 0.50
AI_MAX_CONFIDENCE = 0.49  # AI can never auto-match


@dataclass
class MatchCandidate:
    """A single metadata match candidate with a normalised confidence score.

    The ``confidence`` field is normalised to 0.0-1.0 across all sources so
    that candidates from different sources can be compared.
    """

    source: str  # "fingerprint", "musicbrainz", "existing_tags", "filename", "ai"
    confidence: float  # 0.0 to 1.0
    proposed_metadata: dict[str, Any]
    # Provenance: which external IDs led to this match.
    provenance: dict[str, str] = field(default_factory=dict)

    @property
    def auto_apply(self) -> bool:
        """True if this candidate's confidence is high enough to auto-apply."""
        if self.source == "ai":
            return False  # Plan rule 0.1.9
        return self.confidence >= AUTO_MATCH_THRESHOLD

    @property
    def needs_review(self) -> bool:
        """True if this candidate should go to the review queue."""
        return REVIEW_THRESHOLD <= self.confidence < AUTO_MATCH_THRESHOLD


def _normalise_acoustid_score(score: float) -> float:
    """Normalise AcoustID score (0.0-1.0) to our confidence scale."""
    return min(score, 1.0)


def _normalise_mb_score(score: float) -> float:
    """Normalise MusicBrainz search score (0-100) to 0.0-1.0."""
    return min(score / 100.0, 1.0)


def candidate_from_fingerprint(
    fp: Fingerprint,
    acoustid_results: list[AcoustIDResult],
) -> list[MatchCandidate]:
    """Build candidates from AcoustID fingerprint lookup results."""
    candidates: list[MatchCandidate] = []
    for result in acoustid_results:
        confidence = _normalise_acoustid_score(result.score)
        meta: dict[str, Any] = {}
        if result.title:
            meta["title"] = result.title
        if result.artist:
            meta["artist"] = result.artist
        if result.musicbrainz_recording_id:
            meta["musicbrainz_recording_id"] = result.musicbrainz_recording_id
        provenance: dict[str, str] = {"acoustid_recording_id": result.recording_id or ""}
        if result.musicbrainz_recording_id:
            provenance["musicbrainz_recording_id"] = result.musicbrainz_recording_id
        candidates.append(
            MatchCandidate(
                source="fingerprint",
                confidence=confidence,
                proposed_metadata=meta,
                provenance=provenance,
            )
        )
    return candidates


def candidate_from_musicbrainz(rec: MBRecording) -> MatchCandidate:
    """Build a candidate from a MusicBrainz recording search result."""
    confidence = _normalise_mb_score(rec.score)
    meta: dict[str, Any] = {
        "title": rec.title,
        "artist": rec.artist,
    }
    if rec.recording_id:
        meta["musicbrainz_recording_id"] = rec.recording_id
    if rec.artist_id:
        meta["musicbrainz_artist_id"] = rec.artist_id
    if rec.release_id:
        meta["musicbrainz_release_id"] = rec.release_id
    if rec.release_title:
        meta["album"] = rec.release_title
    if rec.release_date:
        meta["date"] = rec.release_date
    if rec.track_number:
        meta["track"] = str(rec.track_number)
    provenance: dict[str, str] = {"musicbrainz_recording_id": rec.recording_id}
    if rec.release_id:
        provenance["musicbrainz_release_id"] = rec.release_id
    return MatchCandidate(
        source="musicbrainz",
        confidence=confidence,
        proposed_metadata=meta,
        provenance=provenance,
    )


def candidate_from_existing_tags(file: ScannedFile) -> MatchCandidate:
    """Build a candidate from the file's existing ffprobe tags.

    Existing tags are a valid source but have moderate confidence — they
    may be wrong or inconsistent.
    """
    tags = file.tags
    meta: dict[str, Any] = {}
    if tags.get("artist"):
        meta["artist"] = tags["artist"]
    if tags.get("album"):
        meta["album"] = tags["album"]
    if tags.get("title"):
        meta["title"] = tags["title"]
    if tags.get("track"):
        meta["track"] = tags["track"]
    if tags.get("date"):
        meta["date"] = tags["date"]
    if tags.get("album_artist"):
        meta["album_artist"] = tags["album_artist"]
    # Existing tags have moderate confidence.
    return MatchCandidate(
        source="existing_tags",
        confidence=0.60,
        proposed_metadata=meta,
        provenance={"source": "ffprobe_tags"},
    )


def candidate_from_filename(file: ScannedFile) -> MatchCandidate:
    """Build a candidate by parsing the filename and folder structure.

    This is the lowest-confidence deterministic source.
    """
    from pathlib import PurePosixPath

    path = PurePosixPath(file.relative_path)
    parts = path.parts
    meta: dict[str, Any] = {}

    # Try to extract artist/album from folder structure.
    if len(parts) >= 3:
        meta["artist"] = parts[0]
        # Album folder may be "YYYY - Album" or just "Album".
        album_dir = parts[1]
        if " - " in album_dir:
            year_str, album_name = album_dir.split(" - ", 1)
            with contextlib.suppress(ValueError):
                int(year_str.strip())  # validate it's a year
                meta["date"] = year_str.strip()
            meta["album"] = album_name.strip()
        else:
            meta["album"] = album_dir
    elif len(parts) >= 2:
        meta["artist"] = parts[0]
        meta["album"] = parts[1]

    # Try to extract track number and title from filename.
    stem = path.stem
    # "01 - Track Title" or "01. Track Title" or "01 Track Title"
    import re

    match = re.match(r"^(\d+)\s*[-.]\s*(.+)$", stem)
    if match:
        meta["track"] = match.group(1)
        meta["title"] = match.group(2).strip()
    else:
        meta["title"] = stem

    return MatchCandidate(
        source="filename",
        confidence=0.40,
        proposed_metadata=meta,
        provenance={"source": "filename_parse"},
    )


def select_best_candidates(candidates: list[MatchCandidate]) -> list[MatchCandidate]:
    """Sort candidates by confidence and return them.

    The first candidate is the best match. Candidates below
    REVIEW_THRESHOLD are filtered out. AI candidates are always kept
    but never auto-applied (handled in ``auto_apply`` property).
    """
    filtered = [c for c in candidates if c.confidence >= REVIEW_THRESHOLD or c.source == "ai"]
    filtered.sort(key=lambda c: c.confidence, reverse=True)
    return filtered


def match_file(
    file: ScannedFile,
    fingerprint: Fingerprint | None = None,
    acoustid_results: list[AcoustIDResult] | None = None,
    musicbrainz_results: list[MBRecording] | None = None,
) -> list[MatchCandidate]:
    """Run the full matching hierarchy for a single file.

    Returns sorted candidates (best first). The caller decides whether to
    auto-apply the top candidate or send to review.
    """
    candidates: list[MatchCandidate] = []

    # 1. Fingerprint (highest confidence)
    if fingerprint and acoustid_results:
        candidates.extend(candidate_from_fingerprint(fingerprint, acoustid_results))

    # 2. MusicBrainz search
    if musicbrainz_results:
        for rec in musicbrainz_results:
            candidates.append(candidate_from_musicbrainz(rec))

    # 3. Existing tags
    candidates.append(candidate_from_existing_tags(file))

    # 4. Filename/folder
    candidates.append(candidate_from_filename(file))

    return select_best_candidates(candidates)
