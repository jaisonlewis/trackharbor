import { useCallback, useEffect, useState } from "react";
import {
  approveMetadataReview,
  getMetadataReviews,
  rejectMetadataReview,
  rollbackMetadata,
} from "../api";
import type { MetadataReview } from "../api/types";

export default function MetadataReviewPage() {
  const [reviews, setReviews] = useState<MetadataReview[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [busySnapshot, setBusySnapshot] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getMetadataReviews()
      .then(setReviews)
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleApprove = useCallback(
    (id: number) => {
      setBusyId(id);
      setError(null);
      setMessage(null);
      approveMetadataReview(id)
        .then(() => {
          setMessage(`Review ${id} approved.`);
          load();
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setBusyId(null));
    },
    [load],
  );

  const handleReject = useCallback(
    (id: number) => {
      setBusyId(id);
      setError(null);
      setMessage(null);
      rejectMetadataReview(id)
        .then(() => {
          setMessage(`Review ${id} rejected.`);
          load();
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setBusyId(null));
    },
    [load],
  );

  const handleRollback = useCallback(
    (snapshotId: string) => {
      setBusySnapshot(snapshotId);
      setError(null);
      setMessage(null);
      rollbackMetadata(snapshotId)
        .then(() => {
          setMessage(`Snapshot ${snapshotId} rolled back.`);
          load();
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setBusySnapshot(null));
    },
    [load],
  );

  if (loading) return <div className="loading">Loading pending reviews…</div>;
  if (error) return <div className="error">{error}</div>;

  return (
    <div className="page metadata-review">
      <h1>Metadata Review</h1>
      <p className="meta">Approve or reject pending metadata matches.</p>
      {message && <div className="success">{message}</div>}
      {reviews.length === 0 ? (
        <p className="empty">No pending metadata reviews.</p>
      ) : (
        <div className="review-list">
          {reviews.map((review) => (
            <div key={review.review_id} className="review-card">
              <div className="review-header">
                <strong>Review #{review.review_id}</strong>
                <span className="review-confidence">
                  Confidence: {(review.confidence * 100).toFixed(0)}%
                </span>
              </div>
              <div className="review-path">{review.audio_file_path}</div>
              <div className="review-tags">
                <div className="review-tag-group">
                  <h4>Current Tags</h4>
                  <pre className="json-preview">
                    {JSON.stringify(review.current_tags, null, 2)}
                  </pre>
                </div>
                <div className="review-tag-group">
                  <h4>Suggested Tags</h4>
                  <pre className="json-preview">
                    {JSON.stringify(review.suggested_tags, null, 2)}
                  </pre>
                </div>
              </div>
              <div className="review-actions">
                <button
                  className="admin-btn"
                  onClick={() => handleApprove(review.review_id)}
                  disabled={busyId === review.review_id}
                >
                  {busyId === review.review_id ? "…" : "Approve"}
                </button>
                <button
                  className="admin-btn danger"
                  onClick={() => handleReject(review.review_id)}
                  disabled={busyId === review.review_id}
                >
                  {busyId === review.review_id ? "…" : "Reject"}
                </button>
                {review.snapshot_id != null && (
                  <button
                    className="admin-btn"
                    onClick={() => handleRollback(review.snapshot_id as string)}
                    disabled={busySnapshot === review.snapshot_id}
                  >
                    {busySnapshot === review.snapshot_id ? "…" : "Rollback"}
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
