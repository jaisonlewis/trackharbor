import { useState } from "react";
import { Link } from "react-router-dom";
import { usePagination } from "../hooks/usePagination";
import { useInfiniteScroll } from "../hooks/useInfiniteScroll";
import { getAlbums, getArtists, getTracks, artworkCoverUrl } from "../api";
import type { AlbumSummary, ArtistSummary } from "../api/types";
import TrackList from "../components/TrackList";

type Tab = "albums" | "artists" | "songs";

/**
 * MobileLibraryPage — mobile "Library" tab matching the Android wireframe.
 *
 * Shows internal tabs for Albums / Artists / Songs with infinite scroll.
 */
export default function MobileLibraryPage() {
  const [tab, setTab] = useState<Tab>("albums");

  const albumsPag = usePagination<AlbumSummary>(
    (limit, offset) => getAlbums(limit, offset),
    50,
    ["albums"],
  );
  const artistsPag = usePagination<ArtistSummary>(
    (limit, offset) => getArtists(limit, offset),
    50,
    ["artists"],
  );
  const tracksPag = usePagination(
    (limit, offset) => getTracks(limit, offset),
    50,
    ["tracks"],
  );

  const albumsSentinel = useInfiniteScroll(albumsPag.loadMore, {
    hasMore: albumsPag.hasMore,
    loading: albumsPag.loadingMore,
  });
  const artistsSentinel = useInfiniteScroll(artistsPag.loadMore, {
    hasMore: artistsPag.hasMore,
    loading: artistsPag.loadingMore,
  });
  const tracksSentinel = useInfiniteScroll(tracksPag.loadMore, {
    hasMore: tracksPag.hasMore,
    loading: tracksPag.loadingMore,
  });

  return (
    <div className="mobile-library">
      <h1 className="mobile-page-title">Library</h1>
      <div className="mobile-lib-tabs">
        <button
          className={`mobile-lib-tab${tab === "albums" ? " active" : ""}`}
          onClick={() => setTab("albums")}
        >
          Albums
        </button>
        <button
          className={`mobile-lib-tab${tab === "artists" ? " active" : ""}`}
          onClick={() => setTab("artists")}
        >
          Artists
        </button>
        <button
          className={`mobile-lib-tab${tab === "songs" ? " active" : ""}`}
          onClick={() => setTab("songs")}
        >
          Songs
        </button>
      </div>

      {tab === "albums" && (
        <div>
          {albumsPag.loading && <div className="loading">Loading…</div>}
          {albumsPag.error && <div className="error">{albumsPag.error}</div>}
          <div className="album-grid mobile-album-grid">
            {albumsPag.items.map((album: AlbumSummary) => (
              <Link key={album.album_id} to={`/albums/${album.album_id}`} className="album-card">
                <div className="album-card-cover-wrap">
                  <img
                    src={artworkCoverUrl(album.album_id, 200)}
                    alt=""
                    className="album-card-cover"
                    loading="lazy"
                    onError={(e) => { (e.currentTarget as HTMLImageElement).style.opacity = "0.2"; }}
                  />
                </div>
                <span className="album-card-title">{album.title}</span>
                <span className="album-card-artist">{album.artist ?? "Unknown"}</span>
              </Link>
            ))}
          </div>
          {albumsPag.hasMore && (
            <div ref={albumsSentinel} className="infinite-scroll-sentinel">
              {albumsPag.loadingMore && <div className="loading">Loading more…</div>}
            </div>
          )}
        </div>
      )}

      {tab === "artists" && (
        <div>
          {artistsPag.loading && <div className="loading">Loading…</div>}
          {artistsPag.error && <div className="error">{artistsPag.error}</div>}
          <div className="mobile-artist-list">
            {artistsPag.items.map((artist: ArtistSummary) => (
              <Link
                key={artist.artist_id}
                to={`/artists/${artist.artist_id}`}
                className="mobile-artist-row"
              >
                <span className="mobile-artist-avatar">
                  {(artist.name ?? "?").charAt(0).toUpperCase()}
                </span>
                <span className="mobile-artist-name">{artist.name}</span>
                <span className="mobile-artist-count">{artist.album_count} albums</span>
              </Link>
            ))}
          </div>
          {artistsPag.hasMore && (
            <div ref={artistsSentinel} className="infinite-scroll-sentinel">
              {artistsPag.loadingMore && <div className="loading">Loading more…</div>}
            </div>
          )}
        </div>
      )}

      {tab === "songs" && (
        <div>
          {tracksPag.loading && <div className="loading">Loading…</div>}
          {tracksPag.error && <div className="error">{tracksPag.error}</div>}
          <TrackList tracks={tracksPag.items} />
          {tracksPag.hasMore && (
            <div ref={tracksSentinel} className="infinite-scroll-sentinel">
              {tracksPag.loadingMore && <div className="loading">Loading more…</div>}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
