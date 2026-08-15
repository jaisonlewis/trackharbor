"""S2 acceptance: review queue for ambiguous metadata matches."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine

from trackharbor.db.base import Base
from trackharbor.db.models import AudioFile, MetadataCandidate, MetadataReview
from trackharbor.db.session import get_session
from trackharbor.metadata.matcher import MatchCandidate
from trackharbor.metadata.review import (
    approve_review,
    create_review,
    list_pending_reviews,
    reject_review,
)


@pytest.fixture
def db_engine():
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    return engine


def _seed_audio_file(engine) -> int:
    with get_session(engine) as session:
        af = AudioFile(
            relative_path="test.flac",
            file_hash="abc123",
            file_size=1000,
            codec="flac",
            tags={"artist": "Ambiguous"},
            has_embedded_artwork=False,
        )
        session.add(af)
        session.flush()
        return af.id


def test_create_review_stores_candidates(engine):
    audio_file_id = _seed_audio_file(engine)
    candidates = [
        MatchCandidate(
            source="fingerprint", confidence=0.65, proposed_metadata={"title": "Option A"}
        ),
        MatchCandidate(
            source="musicbrainz", confidence=0.60, proposed_metadata={"title": "Option B"}
        ),
    ]

    review_id = create_review(engine, audio_file_id, candidates)

    with get_session(engine) as session:
        review = session.get(MetadataReview, review_id)
        assert review.state == "pending"
        assert review.audio_file_id == audio_file_id

        db_candidates = (
            session.query(MetadataCandidate)
            .filter_by(audio_file_id=audio_file_id)
            .order_by(MetadataCandidate.confidence.desc())
            .all()
        )
        assert len(db_candidates) == 2
        assert db_candidates[0].source == "fingerprint"
        assert db_candidates[0].confidence == 0.65


def test_approve_review(engine):
    audio_file_id = _seed_audio_file(engine)
    candidates = [
        MatchCandidate(source="fingerprint", confidence=0.65, proposed_metadata={"title": "A"}),
        MatchCandidate(source="musicbrainz", confidence=0.60, proposed_metadata={"title": "B"}),
    ]
    review_id = create_review(engine, audio_file_id, candidates)

    # Get the candidate IDs.
    with get_session(engine) as session:
        db_cands = session.query(MetadataCandidate).filter_by(audio_file_id=audio_file_id).all()
        candidate_id = db_cands[0].id

    approve_review(engine, review_id, candidate_id, note="sounds right")

    with get_session(engine) as session:
        review = session.get(MetadataReview, review_id)
        assert review.state == "approved"
        assert review.selected_candidate_id == candidate_id
        assert review.note == "sounds right"
        assert review.resolved_at is not None


def test_reject_review(engine):
    audio_file_id = _seed_audio_file(engine)
    candidates = [MatchCandidate(source="filename", confidence=0.55, proposed_metadata={})]
    review_id = create_review(engine, audio_file_id, candidates)

    reject_review(engine, review_id, note="none match")

    with get_session(engine) as session:
        review = session.get(MetadataReview, review_id)
        assert review.state == "rejected"
        assert review.note == "none match"


def test_list_pending_reviews(engine):
    audio_file_id = _seed_audio_file(engine)
    candidates = [
        MatchCandidate(source="filename", confidence=0.55, proposed_metadata={"title": "X"})
    ]
    create_review(engine, audio_file_id, candidates)

    pending = list_pending_reviews(engine)
    assert len(pending) == 1
    assert pending[0]["state"] == "pending"
    assert len(pending[0]["candidates"]) == 1


def test_approve_nonexistent_review_raises(engine):
    with pytest.raises(ValueError, match="not found"):
        approve_review(engine, 999, 1)


def test_approve_already_resolved_raises(engine):
    audio_file_id = _seed_audio_file(engine)
    candidates = [MatchCandidate(source="filename", confidence=0.55, proposed_metadata={})]
    review_id = create_review(engine, audio_file_id, candidates)

    with get_session(engine) as session:
        db_cands = session.query(MetadataCandidate).filter_by(audio_file_id=audio_file_id).all()
        approve_review(engine, review_id, db_cands[0].id)

    # Second approval should fail.
    with pytest.raises(ValueError, match="not pending"):
        approve_review(engine, review_id, db_cands[0].id)
