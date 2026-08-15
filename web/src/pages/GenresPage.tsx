import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getGenres } from "../api";
import type { GenreSummary } from "../api/types";

export default function GenresPage() {
  const [genres, setGenres] = useState<GenreSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    getGenres()
      .then(setGenres)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="loading">Loading genres…</div>;
  if (error) return <div className="error">{error}</div>;

  return (
    <div className="page">
      <div className="library-tabs">
        <Link to="/albums" className="library-tab">Albums</Link>
        <Link to="/artists" className="library-tab">Artists</Link>
        <Link to="/tracks" className="library-tab">Songs</Link>
        <Link to="/genres" className="library-tab active">Genres</Link>
        <Link to="/search" className="library-tab">Search</Link>
      </div>

      {genres.length === 0 ? (
        <p className="empty">No genres found. Genres are read from your audio files' tags during import.</p>
      ) : (
        <div className="genre-grid">
          {genres.map((genre) => (
            <button
              key={genre.name}
              className={`genre-card${selected === genre.name ? " active" : ""}`}
              onClick={() => setSelected(selected === genre.name ? null : genre.name)}
            >
              <span className="genre-name">{genre.name}</span>
              <span className="genre-meta">
                {genre.album_count} album{genre.album_count !== 1 ? "s" : ""}
                {" · "}
                {genre.track_count} track{genre.track_count !== 1 ? "s" : ""}
              </span>
            </button>
          ))}
        </div>
      )}

      {selected && (
        <div className="genre-detail">
          <h2>{selected}</h2>
          <div className="genre-detail-actions">
            <Link to={`/albums?genre=${encodeURIComponent(selected)}`} className="admin-btn">
              Browse Albums
            </Link>
            <Link to={`/tracks?genre=${encodeURIComponent(selected)}`} className="admin-btn">
              Browse Tracks
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}
