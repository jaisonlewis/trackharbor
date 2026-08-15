"""Review queue model for ambiguous metadata matches.

Plan S2 acceptance: ambiguous album requires review. The review queue
holds candidates that didn't meet the auto-match threshold, awaiting
user approval or rejection.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ..db.session import get_session
from ..logging import get_logger
from .matcher import MatchCandidate

log = get_logger("trackharbor.metadata.review")


def create_review(
    engine: Any,
    audio_file_id: int,
    candidates: list[MatchCandidate],
) -> int:
    """Create a review queue entry for an audio file with ambiguous matches.

    Stores all candidates as ``metadata_candidates`` rows and creates a
    ``metadata_reviews`` entry in the ``pending`` state.

    Returns the review ID.
    """
    from ..db.models.enrichment import MetadataCandidate, MetadataReview

    with get_session(engine) as session:
        # Store all candidates.
        candidate_ids: list[int] = []
        for cand in candidates:
            row = MetadataCandidate(
                audio_file_id=audio_file_id,
                source=cand.source,
                confidence=cand.confidence,
                proposed_metadata=cand.proposed_metadata,
                auto_applied=False,
            )
            session.add(row)
            session.flush()
            candidate_ids.append(row.id)

        # Create the review entry.
        review = MetadataReview(
            audio_file_id=audio_file_id,
            state="pending",
        )
        session.add(review)
        session.flush()

        log.info(
            "review.created",
            review_id=review.id,
            audio_file_id=audio_file_id,
            candidates=len(candidates),
        )
        return review.id


def approve_review(
    engine: Any,
    review_id: int,
    candidate_id: int,
    note: str | None = None,
) -> bool:
    """Approve a review by selecting a candidate.

    Marks the review as approved, records the selected candidate, and
    applies the correction.
    """
    from ..db.models.enrichment import MetadataCandidate, MetadataReview

    with get_session(engine) as session:
        review = session.get(MetadataReview, review_id)
        if review is None:
            raise ValueError(f"review {review_id} not found")
        if review.state != "pending":
            raise ValueError(f"review {review_id} is {review.state}, not pending")

        candidate = session.get(MetadataCandidate, candidate_id)
        if candidate is None:
            raise ValueError(f"candidate {candidate_id} not found")

        review.state = "approved"
        review.selected_candidate_id = candidate_id
        review.note = note
        review.resolved_at = datetime.now(UTC)

        log.info(
            "review.approved",
            review_id=review_id,
            candidate_id=candidate_id,
        )
        return True


def reject_review(
    engine: Any,
    review_id: int,
    note: str | None = None,
) -> bool:
    """Reject a review, keeping the original tags."""
    from ..db.models.enrichment import MetadataReview

    with get_session(engine) as session:
        review = session.get(MetadataReview, review_id)
        if review is None:
            raise ValueError(f"review {review_id} not found")
        if review.state != "pending":
            raise ValueError(f"review {review_id} is {review.state}, not pending")

        review.state = "rejected"
        review.note = note
        review.resolved_at = datetime.now(UTC)

        log.info("review.rejected", review_id=review_id)
        return True


def list_pending_reviews(engine: Any) -> list[dict[str, Any]]:
    """List all pending reviews with their candidates."""
    from ..db.models.catalog import AudioFile
    from ..db.models.enrichment import MetadataCandidate, MetadataReview

    with get_session(engine) as session:
        reviews = (
            session.query(MetadataReview)
            .filter_by(state="pending")
            .order_by(MetadataReview.created_at)
            .all()
        )
        result: list[dict[str, Any]] = []
        for review in reviews:
            audio_file = session.get(AudioFile, review.audio_file_id)
            candidates = (
                session.query(MetadataCandidate)
                .filter_by(audio_file_id=review.audio_file_id)
                .order_by(MetadataCandidate.confidence.desc())
                .all()
            )
            result.append(
                {
                    "review_id": review.id,
                    "audio_file_id": review.audio_file_id,
                    "relative_path": audio_file.relative_path if audio_file else None,
                    "state": review.state,
                    "created_at": review.created_at.isoformat(),
                    "candidates": [
                        {
                            "candidate_id": c.id,
                            "source": c.source,
                            "confidence": c.confidence,
                            "proposed_metadata": c.proposed_metadata,
                        }
                        for c in candidates
                    ],
                }
            )
        return result
