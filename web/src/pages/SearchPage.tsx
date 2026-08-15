import { useState } from "react";
import { Link } from "react-router-dom";
import { search } from "../api";
import type { SearchResponse } from "../api/types";
import TrackList from "../components/TrackList";

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    search(query)
      .then(setResults)
      .catch(() => setResults(null))
      .finally(() => setLoading(false));
  };

  return (
    <div className="page">
      <h1>Search</h1>
      <form onSubmit={handleSearch} className="search-form">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search artists, albums, tracks…"
          className="search-input"
        />
        <button type="submit" disabled={loading}>Search</button>
      </form>

      {results && (
        <div className="search-results">
          {results.artists.length > 0 && (
            <section>
              <h2>Artists</h2>
              {results.artists.map((a) => (
                <Link key={a.artist_id} to={`/artists/${a.artist_id}`} className="result-item">
                  {a.name}
                </Link>
              ))}
            </section>
          )}
          {results.albums.length > 0 && (
            <section>
              <h2>Albums</h2>
              {results.albums.map((a) => (
                <Link key={a.album_id} to={`/albums/${a.album_id}`} className="result-item">
                  {a.title} — {a.artist}
                </Link>
              ))}
            </section>
          )}
          {results.tracks.length > 0 && (
            <section>
              <h2>Tracks</h2>
              <TrackList tracks={results.tracks} />
            </section>
          )}
          {results.artists.length === 0 && results.albums.length === 0 && results.tracks.length === 0 && (
            <p className="empty">No results found.</p>
          )}
        </div>
      )}
    </div>
  );
}
