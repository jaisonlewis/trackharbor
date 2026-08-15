import { Link } from "react-router-dom";
import { artworkCoverUrl, getAlbums } from "../api";
import type { AlbumSummary } from "../api/types";
import { usePagination } from "../hooks/usePagination";

export default function RecentlyAddedPage() {
  // Recently added = albums sorted by created_at desc (default API order with limit)
  const { items, loading, error } = usePagination<AlbumSummary>(
    (limit, offset) => getAlbums(limit, offset),
    24,
  );

  if (loading) return <div className="loading">Loading…</div>;
  if (error) return <div className="error">{error}</div>;

  return (
    <div className="page">
      <h1>Recently Added</h1>
      {items.length === 0 ? (
        <p className="empty">No albums yet.</p>
      ) : (
        <div className="card-grid">
          {items.map((album) => (
            <Link key={album.album_id} to={`/albums/${album.album_id}`} className="card">
              <div className="cover-placeholder">
                <img
                  src={artworkCoverUrl(album.album_id, 150)}
                  alt=""
                  className="album-cover-img"
                  loading="lazy"
                  onError={(e) => {
                    (e.currentTarget as HTMLImageElement).style.display = "none";
                  }}
                />
              </div>
              <div className="card-title">{album.title}</div>
              <div className="card-subtitle">{album.artist}</div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
