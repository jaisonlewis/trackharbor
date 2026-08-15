import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getHistory } from "../api";
import type { PlayHistoryEntry } from "../api/types";

export default function HistoryPage() {
  const [history, setHistory] = useState<PlayHistoryEntry[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getHistory(100)
      .then(setHistory)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="loading">Loading history…</div>;

  return (
    <div className="page">
      <h1>Play History</h1>
      {history.length === 0 ? (
        <p className="empty">No plays recorded yet.</p>
      ) : (
        <ul className="list">
          {history.map((entry, i) => (
            <li key={i} className="list-item">
              <span className="list-title">{entry.title}</span>
              <span className="list-meta">
                {entry.artist_id ? (
                  <Link to={`/artists/${entry.artist_id}`}>{entry.artist}</Link>
                ) : (
                  entry.artist
                )}
                {entry.album_id ? (
                  <> — <Link to={`/albums/${entry.album_id}`}>{entry.album}</Link></>
                ) : null}
              </span>
              <span className="list-meta">{new Date(entry.played_at).toLocaleString()}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
