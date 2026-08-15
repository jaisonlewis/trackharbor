import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  addFavourite,
  artworkCoverUrl,
  exportUrl,
  getAlbum,
  getAlbumTracks,
  getFavourites,
  getTrack,
  removeFavourite,
} from "../api";
import type { AlbumDetail, TrackDetail, TrackSummary } from "../api/types";
import ArtworkPicker from "../components/ArtworkPicker";
import TrackList from "../components/TrackList";
import LyricsView from "../components/LyricsView";
import MobileBackBar from "../components/MobileBackBar";
import { usePlayer } from "../context/PlayerContext";
import { useIsMobile } from "../hooks/useIsMobile";

export default function AlbumDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [album, setAlbum] = useState<AlbumDetail | null>(null);
  const [tracks, setTracks] = useState<TrackSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showAbout, setShowAbout] = useState(false);
  const [favouriteTrackIds, setFavouriteTrackIds] = useState<Set<number>>(new Set());
  const [favouriteBusy, setFavouriteBusy] = useState<number | null>(null);
  const [firstTrackDetail, setFirstTrackDetail] = useState<TrackDetail | null>(null);
  const [showArtworkPicker, setShowArtworkPicker] = useState(false);
  const [coverVersion, setCoverVersion] = useState(0);
  const isMobile = useIsMobile();

  const { current, isPlaying, currentTime, seek, playAlbum } = usePlayer();

  useEffect(() => {
    if (!id) return;
    const albumId = parseInt(id, 10);
    Promise.all([getAlbum(albumId), getAlbumTracks(albumId)])
      .then(([a, t]) => {
        setAlbum(a);
        setTracks(t);
        if (t.length > 0) {
          getTrack(t[0].track_id).then(setFirstTrackDetail).catch(() => {});
        }
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [id]);

  useEffect(() => {
    getFavourites()
      .then((favs) => setFavouriteTrackIds(new Set(favs.map((f) => f.track_id))))
      .catch(() => {});
  }, []);

  const handleSeek = (time: number) => seek(time);

  const toggleFavourite = useCallback(
    (trackId: number) => {
      setFavouriteBusy(trackId);
      const isFav = favouriteTrackIds.has(trackId);
      const action = isFav ? removeFavourite(trackId) : addFavourite(trackId);
      action
        .then(() => {
          setFavouriteTrackIds((prev) => {
            const next = new Set(prev);
            if (isFav) next.delete(trackId);
            else next.add(trackId);
            return next;
          });
        })
        .catch(() => {})
        .finally(() => setFavouriteBusy(null));
    },
    [favouriteTrackIds],
  );

  if (loading) return <div className="loading">Loading…</div>;
  if (error) return <div className="error">{error}</div>;
  if (!album) return <div className="error">Album not found</div>;

  const totalDuration = tracks.reduce(
    (sum, t) => sum + (t.duration_seconds ?? 0),
    0,
  );
  const totalMin = Math.round(totalDuration / 60);

  const downloadHref = firstTrackDetail?.audio_file_id
    ? exportUrl(firstTrackDetail.audio_file_id)
    : undefined;

  return (
    <div className="page">
      {isMobile ? (
        <MobileBackBar title={album?.title} />
      ) : (
        <Link to="/albums" className="back-link">← Library</Link>
      )}

      <div className="album-detail-header">
        <div
          className="album-detail-cover-wrapper"
          onClick={() => setShowArtworkPicker(true)}
          title="Click to change album artwork"
        >
          <img
            src={`${artworkCoverUrl(album.album_id, 200)}&v=${coverVersion}`}
            alt={album.title}
            className="album-detail-cover"
            onError={(e) => {
              const img = e.currentTarget as HTMLImageElement;
              img.style.visibility = "hidden";
              img.parentElement?.classList.add("cover-error");
            }}
          />
          <div className="album-detail-cover-overlay">
            <span>Change Artwork</span>
          </div>
        </div>
        <div className="album-detail-info">
          <span className="album-detail-type">Album</span>
          <h1 className="album-detail-title">{album.title}</h1>
          <span className="album-detail-meta">
            {album.artist_id ? (
              <Link to={`/artists/${album.artist_id}`}>{album.artist ?? "Unknown"}</Link>
            ) : (
              (album.artist ?? "Unknown")
            )} · {album.year ?? ""} · {album.track_count} tracks · {totalMin} min
          </span>
          <div className="album-detail-actions">
            <button onClick={() => playAlbum(tracks as never)}>▶ Play</button>
            <button
              className="admin-btn"
              onClick={() => playAlbum([...tracks].sort(() => Math.random() - 0.5) as never)}
            >
              Shuffle
            </button>
            {downloadHref && (
              <a
                className="icon-btn"
                title="Download first track"
                href={downloadHref}
                download
              >
                ⤓
              </a>
            )}
          </div>
        </div>
      </div>

      <TrackList
        tracks={tracks}
        favouriteTrackIds={favouriteTrackIds}
        onToggleFavourite={toggleFavourite}
        favouriteBusy={favouriteBusy}
      />

      <details className="about-copy" open={showAbout}>
        <summary
          className="about-copy-summary"
          onClick={(e) => { e.preventDefault(); setShowAbout(!showAbout); }}
        >
          About this copy {showAbout ? "▾" : "▸"}
        </summary>
        {showAbout && (
          <div className="about-copy-content">
            <div className="about-copy-row">
              <span className="about-copy-label">Album ID</span>
              <span className="about-copy-value">{album.album_id}</span>
            </div>
            <div className="about-copy-row">
              <span className="about-copy-label">MusicBrainz ID</span>
              <span className="about-copy-value">{album.musicbrainz_id ?? "Not tagged"}</span>
            </div>
            <div className="about-copy-row">
              <span className="about-copy-label">Added to library</span>
              <span className="about-copy-value">
                {album.created_at ? new Date(album.created_at).toLocaleDateString() : "Unknown"}
              </span>
            </div>
            <div className="about-copy-row">
              <span className="about-copy-label">Track count</span>
              <span className="about-copy-value">{album.track_count}</span>
            </div>
          </div>
        )}
      </details>

      <LyricsView
        audioFileId={current?.audio_file_id ?? null}
        currentTime={currentTime}
        isPlaying={isPlaying}
        onSeek={handleSeek}
      />

      <ArtworkPicker
        albumId={album.album_id}
        albumTitle={album.title}
        open={showArtworkPicker}
        onClose={() => setShowArtworkPicker(false)}
        onArtworkChanged={() => setCoverVersion((v) => v + 1)}
      />
    </div>
  );
}
