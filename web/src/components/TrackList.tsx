import type { TrackSummary } from "../api/types";
import { getTrack, exportUrl } from "../api";
import { usePlayer } from "../context/PlayerContext";
import { useState } from "react";
import { Link } from "react-router-dom";
import AddToPlaylistMenu from "./AddToPlaylistMenu";
import { useIsMobile } from "../hooks/useIsMobile";

interface TrackListProps {
  tracks: TrackSummary[];
  favouriteTrackIds?: Set<number>;
  onToggleFavourite?: (trackId: number) => void;
  favouriteBusy?: number | null;
}

export default function TrackList({
  tracks,
  favouriteTrackIds,
  onToggleFavourite,
  favouriteBusy,
}: TrackListProps) {
  const { playTrack, playAlbum, addToQueue } = usePlayer();
  const [loading, setLoading] = useState<number | null>(null);
  const [playingAll, setPlayingAll] = useState(false);
  const [exportMenu, setExportMenu] = useState<number | null>(null);
  const isMobile = useIsMobile();

  const handlePlay = async (trackId: number) => {
    setLoading(trackId);
    try {
      const detail = await getTrack(trackId);
      playTrack(detail);
    } finally {
      setLoading(null);
    }
  };

  const handleAddToQueue = async (trackId: number) => {
    setLoading(trackId);
    try {
      const detail = await getTrack(trackId);
      addToQueue(detail);
    } finally {
      setLoading(null);
    }
  };

  const handlePlayAll = async () => {
    if (tracks.length === 0) return;
    setPlayingAll(true);
    try {
      const details = await Promise.all(tracks.map((t) => getTrack(t.track_id)));
      playAlbum(details);
    } finally {
      setPlayingAll(false);
    }
  };

  // S6: download/export a track. Opens the export URL which triggers a file download.
  const handleDownload = async (trackId: number, profile?: string) => {
    setExportMenu(null);
    const detail = await getTrack(trackId);
    if (!detail.audio_file_id) return;
    const url = exportUrl(detail.audio_file_id, profile);
    window.open(url, "_blank");
  };

  return (
    <div className="track-list-wrap">
      <div className="track-list-actions">
        <button
          onClick={handlePlayAll}
          disabled={playingAll || tracks.length === 0}
          className="play-all-btn"
        >
          {playingAll ? "Loading…" : "▶ Play All"}
        </button>
      </div>

      {isMobile ? (
        <div className="track-cards">
          {tracks.map((track) => (
            <div key={track.track_id} className="track-card">
              <button
                className="track-card-play"
                onClick={() => handlePlay(track.track_id)}
                disabled={loading === track.track_id}
                aria-label="Play"
              >
                {loading === track.track_id ? "…" : "▶"}
              </button>
              <div className="track-card-info">
                <span className="track-card-title">{track.title}</span>
                <div className="track-card-meta">
                  {track.artist_id ? (
                    <Link to={`/artists/${track.artist_id}`}>{track.artist ?? "-"}</Link>
                  ) : (
                    <span>{track.artist ?? "-"}</span>
                  )}
                  {" · "}
                  {track.album_id ? (
                    <Link to={`/albums/${track.album_id}`}>{track.album ?? "-"}</Link>
                  ) : (
                    <span>{track.album ?? "-"}</span>
                  )}
                </div>
              </div>
              <span className="track-card-duration">{formatDuration(track.duration_seconds)}</span>
              <div className="track-card-actions">
                {onToggleFavourite && (
                  <button
                    onClick={() => onToggleFavourite(track.track_id)}
                    disabled={favouriteBusy === track.track_id}
                    className="play-btn"
                    aria-label={favouriteTrackIds?.has(track.track_id) ? "Unfavourite" : "Favourite"}
                  >
                    {favouriteTrackIds?.has(track.track_id) ? "♥" : "♡"}
                  </button>
                )}
                <AddToPlaylistMenu trackId={track.track_id} />
              </div>
            </div>
          ))}
        </div>
      ) : (
        <table className="track-list">
          <thead>
            <tr>
              <th>#</th>
              <th>Title</th>
              <th>Artist</th>
              <th>Album</th>
              <th>Duration</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {tracks.map((track) => (
              <tr key={track.track_id}>
                <td>{track.track_number ?? "-"}</td>
                <td>{track.title}</td>
                <td>
                  {track.artist_id ? (
                    <Link to={`/artists/${track.artist_id}`}>{track.artist ?? "-"}</Link>
                  ) : (
                    (track.artist ?? "-")
                  )}
                </td>
                <td>
                  {track.album_id ? (
                    <Link to={`/albums/${track.album_id}`}>{track.album ?? "-"}</Link>
                  ) : (
                    (track.album ?? "-")
                  )}
                </td>
                <td>{formatDuration(track.duration_seconds)}</td>
                <td className="track-actions">
                  <button
                    onClick={() => handlePlay(track.track_id)}
                    disabled={loading === track.track_id}
                    className="play-btn"
                    title="Play"
                    aria-label="Play"
                  >
                    {loading === track.track_id ? "…" : "▶"}
                  </button>
                  <button
                    onClick={() => handleAddToQueue(track.track_id)}
                    disabled={loading === track.track_id}
                    className="play-btn"
                    title="Add to Queue"
                    aria-label="Add to Queue"
                  >
                    ＋
                  </button>
                  {onToggleFavourite && (
                    <button
                      onClick={() => onToggleFavourite(track.track_id)}
                      disabled={favouriteBusy === track.track_id}
                      className="play-btn"
                      title={favouriteTrackIds?.has(track.track_id) ? "Unfavourite" : "Favourite"}
                      aria-label={favouriteTrackIds?.has(track.track_id) ? "Unfavourite" : "Favourite"}
                    >
                      {favouriteTrackIds?.has(track.track_id) ? "♥" : "♡"}
                    </button>
                  )}
                  <div className="download-wrap">
                    <button
                      onClick={() => setExportMenu(exportMenu === track.track_id ? null : track.track_id)}
                      className="play-btn"
                      title="Download / Export"
                      aria-label="Download"
                    >
                      ⬇
                    </button>
                    {exportMenu === track.track_id && (
                      <div className="export-menu">
                        <button onClick={() => handleDownload(track.track_id)}>Original</button>
                        <button onClick={() => handleDownload(track.track_id, "opus_160")}>Opus 160k</button>
                        <button onClick={() => handleDownload(track.track_id, "mp3_192")}>MP3 192k</button>
                        <button onClick={() => handleDownload(track.track_id, "aac_m4a_192")}>AAC/M4A 192k</button>
                      </div>
                    )}
                  </div>
                  <AddToPlaylistMenu trackId={track.track_id} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function formatDuration(seconds: number | null): string {
  if (!seconds) return "--:--";
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}
