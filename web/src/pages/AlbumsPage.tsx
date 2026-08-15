import { Link, NavLink, useSearchParams } from "react-router-dom";
import { artworkCoverUrl, getAlbums } from "../api";
import type { AlbumSummary } from "../api/types";
import { useInfiniteScroll } from "../hooks/useInfiniteScroll";
import { usePagination } from "../hooks/usePagination";

export default function AlbumsPage() {
  const [params] = useSearchParams();
  const genre = params.get("genre") ?? undefined;
  const yearParam = params.get("year");
  const year = yearParam ? parseInt(yearParam, 10) : undefined;

  const { items, loading, loadingMore, error, hasMore, loadMore } =
    usePagination<AlbumSummary>(
      (limit, offset) => getAlbums(limit, offset, genre, year),
      50,
      [genre, year],
    );

  const sentinelRef = useInfiniteScroll(loadMore, { hasMore, loading: loadingMore });

  return (
    <div className="page">
      <div className="library-tabs">
        <NavLink to="/albums" end className="library-tab active">Albums</NavLink>
        <NavLink to="/artists" className="library-tab">Artists</NavLink>
        <NavLink to="/tracks" className="library-tab">Songs</NavLink>
        <NavLink to="/genres" className="library-tab">Genres</NavLink>
        <NavLink to="/search" className="library-tab">Search</NavLink>
      </div>

      {(genre || year) && (
        <div className="genre-filter-bar">
          {genre && <span>Genre: <strong>{genre}</strong></span>}
          {year && <span>Year: <strong>{year}</strong></span>}
          <Link to="/albums" className="genre-filter-clear">Clear</Link>
        </div>
      )}

      {loading ? (
        <div className="loading">Loading albums…</div>
      ) : error ? (
        <div className="error">{error}</div>
      ) : items.length === 0 ? (
        <p className="empty">
          {genre ? `No albums found in genre "${genre}".` : "No albums found. Start a scan from Admin to import music."}
        </p>
      ) : (
        <>
          <div className="album-grid">
            {items.map((album) => (
              <Link key={album.album_id} to={`/albums/${album.album_id}`} className="album-card">
                <div className="album-card-cover-wrap">
                  <img
                    src={artworkCoverUrl(album.album_id, 200)}
                    alt=""
                    className="album-card-cover"
                    loading="lazy"
                    onError={(e) => {
                      (e.currentTarget as HTMLImageElement).style.opacity = "0.2";
                    }}
                  />
                </div>
                <span className="album-card-title">{album.title}</span>
                <span className="album-card-artist">
                  {album.artist ?? "Unknown"}{album.year ? ` · ${album.year}` : ""}
                </span>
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
