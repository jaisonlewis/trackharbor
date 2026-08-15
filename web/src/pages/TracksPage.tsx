import { Link, useSearchParams } from "react-router-dom";
import { getTracks } from "../api";
import type { TrackSummary } from "../api/types";
import { useInfiniteScroll } from "../hooks/useInfiniteScroll";
import { usePagination } from "../hooks/usePagination";
import TrackList from "../components/TrackList";

export default function TracksPage() {
  const [params] = useSearchParams();
  const genre = params.get("genre") ?? undefined;

  const { items, total, loading, loadingMore, error, hasMore, loadMore } =
    usePagination<TrackSummary>((limit, offset) => getTracks(limit, offset, genre), 50, [genre]);

  const sentinelRef = useInfiniteScroll(loadMore, { hasMore, loading: loadingMore });

  if (loading) return <div className="loading">Loading tracks…</div>;
  if (error) return <div className="error">{error}</div>;

  return (
    <div className="page tracks-page">
      <div className="library-tabs">
        <Link to="/albums" className="library-tab">Albums</Link>
        <Link to="/artists" className="library-tab">Artists</Link>
        <Link to="/tracks" className="library-tab active">Songs</Link>
        <Link to="/genres" className="library-tab">Genres</Link>
        <Link to="/search" className="library-tab">Search</Link>
      </div>

      <h1>All Tracks</h1>
      <p className="meta">
        {total} track{total !== 1 ? "s" : ""} in library
        {genre ? ` · genre: ${genre}` : ""}
      </p>

      {genre && (
        <div className="genre-filter-bar">
          <span>Filtered by genre: <strong>{genre}</strong></span>
          <Link to="/tracks" className="genre-filter-clear">Clear</Link>
        </div>
      )}

      {items.length === 0 ? (
        <p className="empty">
          {genre ? `No tracks found in genre "${genre}".` : "No tracks yet."}
        </p>
      ) : (
        <>
          <TrackList tracks={items} />
          {hasMore && (
            <div ref={sentinelRef} className="infinite-scroll-sentinel">
              {loadingMore && <div className="loading">Loading more…</div>}
            </div>
          )}
        </>
      )}
    </div>
  );
}
