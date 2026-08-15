import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getAlbums } from "../api";
import type { AlbumSummary } from "../api/types";

export default function YearsPage() {
  const [albums, setAlbums] = useState<AlbumSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    // Fetch a large batch to aggregate decades client-side
    getAlbums(200, 0)
      .then((res) => setAlbums(res.items))
      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="loading">Loading years…</div>;
  if (error) return <div className="error">{error}</div>;

  // Group by decade
  const decades = new Map<number, { count: number; years: Set<number> }>();
  for (const album of albums) {
    if (!album.year) continue;
    const decade = Math.floor(album.year / 10) * 10;
    const entry = decades.get(decade) ?? { count: 0, years: new Set<number>() };
    entry.count += 1;
    entry.years.add(album.year);
    decades.set(decade, entry);
  }

  const sortedDecades = [...decades.entries()].sort((a, b) => b[0] - a[0]);

  return (
    <div className="page">
      <div className="library-tabs">
        <Link to="/albums" className="library-tab">Albums</Link>
        <Link to="/artists" className="library-tab">Artists</Link>
        <Link to="/tracks" className="library-tab">Songs</Link>
        <Link to="/genres" className="library-tab">Genres</Link>
        <Link to="/years" className="library-tab active">Years</Link>
        <Link to="/search" className="library-tab">Search</Link>
      </div>

      {sortedDecades.length === 0 ? (
        <p className="empty">No albums with year tags found. Years are read from your audio files' date tags during import.</p>
      ) : (
        <div className="genre-grid">
          {sortedDecades.map(([decade, info]) => (
            <div key={decade} className="year-decade-group">
              <Link to={`/albums?year=${decade}`} className="genre-card">
                <span className="genre-name">{decade}s</span>
                <span className="genre-meta">
                  {info.count} album{info.count !== 1 ? "s" : ""}
                </span>
              </Link>
              <div className="year-list">
                {[...info.years].sort().reverse().map((year) => (
                  <Link
                    key={year}
                    to={`/albums?year=${year}`}
                    className="year-link"
                  >
                    {year}
                  </Link>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
