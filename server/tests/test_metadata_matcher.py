"""S2 acceptance: metadata candidate matching and confidence scoring."""

from __future__ import annotations

from trackharbor.ingest.scanner import ScannedFile
from trackharbor.metadata.acoustid import AcoustIDResult
from trackharbor.metadata.fingerprint import Fingerprint
from trackharbor.metadata.matcher import (
    AUTO_MATCH_THRESHOLD,
    REVIEW_THRESHOLD,
    candidate_from_existing_tags,
    candidate_from_filename,
    candidate_from_fingerprint,
    candidate_from_musicbrainz,
    match_file,
    select_best_candidates,
)
from trackharbor.metadata.musicbrainz import MBRecording


def _make_scanned_file(**kwargs) -> ScannedFile:
    defaults = {
        "relative_path": "Artist/2020 - Album/01 - Track.flac",
        "absolute_path": "/tmp/Artist/2020 - Album/01 - Track.flac",
        "file_hash": "abc123",
        "file_size": 1000,
        "codec": "flac",
        "sample_rate": 44100,
        "bit_rate": 800000,
        "channels": 2,
        "bit_depth": 16,
        "duration": 180.0,
        "tags": {
            "artist": "Test Artist",
            "album": "Test Album",
            "title": "Test Track",
            "track": "1",
            "date": "2020",
        },
        "has_embedded_artwork": False,
        "format": "flac",
    }
    defaults.update(kwargs)
    return ScannedFile(**defaults)


def test_candidate_from_fingerprint_high_confidence():
    results = [
        AcoustIDResult(
            recording_id="rec1",
            musicbrainz_recording_id="mb-rec-1",
            title="Test Track",
            artist="Test Artist",
            score=0.95,
        )
    ]
    candidates = candidate_from_fingerprint(
        Fingerprint(duration=180.0, fingerprint="fp123"), results
    )
    assert len(candidates) == 1
    assert candidates[0].source == "fingerprint"
    assert candidates[0].confidence == 0.95
    assert candidates[0].auto_apply is True
    assert candidates[0].provenance["musicbrainz_recording_id"] == "mb-rec-1"


def test_candidate_from_musicbrainz():
    rec = MBRecording(
        recording_id="mb-rec-1",
        title="Test Track",
        artist="Test Artist",
        release_id="mb-rel-1",
        release_title="Test Album",
        release_date="2020-01-01",
        track_number=1,
        score=98.0,
    )
    cand = candidate_from_musicbrainz(rec)
    assert cand.source == "musicbrainz"
    assert cand.confidence == 0.98
    assert cand.auto_apply is True
    assert cand.proposed_metadata["title"] == "Test Track"
    assert cand.proposed_metadata["album"] == "Test Album"


def test_candidate_from_existing_tags():
    file = _make_scanned_file()
    cand = candidate_from_existing_tags(file)
    assert cand.source == "existing_tags"
    assert cand.confidence == 0.60
    assert cand.needs_review is True
    assert cand.proposed_metadata["artist"] == "Test Artist"


def test_candidate_from_filename_parses_structure():
    file = _make_scanned_file(
        relative_path="Joy Division/1980 - Closer/04 - Decades.flac",
        tags={},
    )
    cand = candidate_from_filename(file)
    assert cand.source == "filename"
    assert cand.confidence == 0.40
    assert cand.proposed_metadata["artist"] == "Joy Division"
    assert cand.proposed_metadata["album"] == "Closer"
    assert cand.proposed_metadata["date"] == "1980"
    assert cand.proposed_metadata["track"] == "04"
    assert cand.proposed_metadata["title"] == "Decades"


def test_candidate_from_filename_flat_file():
    file = _make_scanned_file(relative_path="loose_track.flac", tags={})
    cand = candidate_from_filename(file)
    assert cand.proposed_metadata["title"] == "loose_track"


def test_select_best_candidates_filters_low_confidence():
    candidates = [
        candidate_from_filename(_make_scanned_file()),  # 0.40
        candidate_from_existing_tags(_make_scanned_file()),  # 0.60
    ]
    selected = select_best_candidates(candidates)
    # filename (0.40) is below REVIEW_THRESHOLD (0.50), should be filtered.
    assert len(selected) == 1
    assert selected[0].source == "existing_tags"


def test_select_best_candidates_sorts_by_confidence():
    file = _make_scanned_file()
    candidates = [
        candidate_from_filename(file),  # 0.40
        candidate_from_existing_tags(file),  # 0.60
    ]
    # Add a high-confidence fingerprint candidate.
    candidates.extend(
        candidate_from_fingerprint(
            Fingerprint(duration=180.0, fingerprint="fp"),
            [
                AcoustIDResult(
                    recording_id="r",
                    musicbrainz_recording_id="m",
                    title="T",
                    artist="A",
                    score=0.95,
                )
            ],
        )
    )
    selected = select_best_candidates(candidates)
    assert selected[0].source == "fingerprint"
    assert selected[0].confidence == 0.95


def test_match_file_full_hierarchy():
    file = _make_scanned_file()
    fp = Fingerprint(duration=180.0, fingerprint="fp123")
    acoustid_results = [
        AcoustIDResult(
            recording_id="rec1",
            musicbrainz_recording_id="mb-1",
            title="Test Track",
            artist="Test Artist",
            score=0.90,
        )
    ]
    mb_results = [
        MBRecording(
            recording_id="mb-1",
            title="Test Track",
            artist="Test Artist",
            score=95.0,
        )
    ]
    candidates = match_file(file, fp, acoustid_results, mb_results)
    # Fingerprint should be first (0.90 > MB 0.95? No, MB is 0.95)
    # Actually MB score 95 -> 0.95, fingerprint 0.90. MB is higher.
    assert candidates[0].confidence >= candidates[1].confidence
    assert all(c.confidence >= REVIEW_THRESHOLD for c in candidates if c.source != "ai")


def test_ai_candidate_never_auto_applies():
    """Plan rule 0.1.9: AI cannot auto-apply even with high confidence."""
    from trackharbor.metadata.matcher import MatchCandidate

    ai_cand = MatchCandidate(
        source="ai",
        confidence=0.99,
        proposed_metadata={"title": "AI Guess"},
    )
    assert ai_cand.auto_apply is False


def test_auto_match_threshold():
    """Verify threshold constants are sensible."""
    assert AUTO_MATCH_THRESHOLD == 0.85
    assert REVIEW_THRESHOLD == 0.50
