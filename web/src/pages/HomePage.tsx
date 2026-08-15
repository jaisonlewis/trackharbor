import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { artworkCoverUrl, getAlbums } from "../api";
import type { AlbumSummary } from "../api/types";
import { usePlayer } from "../context/PlayerContext";

export default function HomePage() {
  const { current, isPlaying, toggle } = usePlayer();
  const [recentAlbums, setRecentAlbums] = useState<AlbumSummary[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    getAlbums(12, 0)
      .then((res) => setRecentAlbums(res.items))
      .catch(() => {
        // API may not be available in dev/preview
      })
      .finally(() => setLoading(false));
  }, []);

  const radioQuickPicks = ["My Mix", "Party", "Sad", "Relax", "Focus", "90s", "New"];

  return (
    <div className="page">
      {/* Continue Listening */}
      <section className="home-section">
        <h2 className="home-section-title">Continue Listening</h2>
        {current ? (
          <div className="continue-listening" onClick={toggle}>
            <div className="cover-placeholder">
              {current.album_id && (
                <img
                  src={artworkCoverUrl(current.album_id, 56)}
                  alt=""
                  className="album-cover-img"
                  onError={(e) => {
                    (e.currentTarget as HTMLImageElement).style.display = "none";
                  }}
                />
              )}
            </div>
            <div className="continue-listening-info">
              <span className="continue-listening-title">{current.title}</span>
              <span className="continue-listening-artist">
                {current.artist_id ? (
                  <Link to={`/artists/${current.artist_id}`}>{current.artist ?? "Unknown Artist"}</Link>
                ) : (
                  (current.artist ?? "Unknown Artist")
                )}
                {current.album_id ? (
                  <> — <Link to={`/albums/${current.album_id}`}>{current.album}</Link></>
                ) : current.album ? (
                  ` — ${current.album}`
                ) : null}
              </span>
            </div>
            <span className="player-btn" style={{ marginLeft: "auto" }}>
              {isPlaying ? "⏸" : "▶"}
            </span>
          </div>
        ) : (
          <div className="continue-listening">
            <div className="cover-placeholder" />
            <div className="continue-listening-info">
              <span className="continue-listening-title">Nothing playing</span>
              <span className="continue-listening-artist">Pick a track to start</span>
            </div>
          </div>
        )}
      </section>

      {/* Library Radio */}
      <section className="home-section">
        <h2 className="home-section-title">Library Radio</h2>
        <div className="radio-quick-row">
          {radioQuickPicks.map((label) => (
            <Link key={label} to="/radio" className="radio-quick-btn">
              {label}
            </Link>
          ))}
        </div>
      </section>

      {/* Recently Added */}
      <section className="home-section">
        <h2 className="home-section-title">Recently Added</h2>
        {loading ? (
          <div className="loading">Loading…</div>
        ) : recentAlbums.length === 0 ? (
          <div className="empty">No albums yet. Start a scan from Admin to import music.</div>
        ) : (
          <div className="card-grid">
            {recentAlbums.map((album) => (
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
                <div className="card-subtitle">
                  {album.artist ?? "Unknown"}{album.year ? ` · ${album.year}` : ""}
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
