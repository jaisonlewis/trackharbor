import { Link } from "react-router-dom";
import { getArtists } from "../api";
import type { ArtistSummary } from "../api/types";
import { useInfiniteScroll } from "../hooks/useInfiniteScroll";
import { usePagination } from "../hooks/usePagination";

export default function ArtistsPage() {
  const { items, total, loading, loadingMore, error, hasMore, loadMore } =
    usePagination<ArtistSummary>((limit, offset) => getArtists(limit, offset));

  const sentinelRef = useInfiniteScroll(loadMore, { hasMore, loading: loadingMore });

  if (loading) return <div className="loading">Loading artists…</div>;
  if (error) return <div className="error">{error}</div>;

  return (
    <div className="page">
      <h1>Artists</h1>
      <p className="meta">{total} artists</p>
      {items.length === 0 ? (
        <p className="empty">No artists found. Scan some music first.</p>
      ) : (
        <>
          <div className="artist-grid">
            {items.map((artist) => (
              <Link key={artist.artist_id} to={`/artists/${artist.artist_id}`} className="artist-card">
                <span className="artist-card-avatar">
                  {(artist.name ?? "?").charAt(0).toUpperCase()}
                </span>
                <span className="artist-card-name">{artist.name}</span>
                <span className="artist-card-count">{artist.album_count} albums</span>
              </Link>
            ))}
          </div>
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
