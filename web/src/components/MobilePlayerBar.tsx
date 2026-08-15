import { useState } from "react";
import { Link } from "react-router-dom";
import { usePlayer, type StreamQuality } from "../context/PlayerContext";
import { artworkCoverUrl } from "../api";
import LyricsView from "./LyricsView";
import AddToPlaylistMenu from "./AddToPlaylistMenu";

function formatTime(seconds: number): string {
  if (!seconds || !isFinite(seconds)) return "--:--";
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

/**
 * MobilePlayerBar — compact player for phone screens.
 *
 * Shows a slim bar with artwork, title/artist, play/pause, and next.
 * Tapping the bar expands a full-screen "now playing" view with
 * seek bar, lyrics, quality, volume, and all controls.
 */
export default function MobilePlayerBar() {
  const {
    current,
    isPlaying,
    currentTime,
    duration,
    volume,
    shuffle,
    repeat,
    quality,
    isRemote,
    replayGainMode,
    toggle,
    stop,
    next,
    previous,
    seek,
    setVolume,
    toggleShuffle,
    cycleRepeat,
    setQuality,
    cycleReplayGain,
  } = usePlayer();

  const [expanded, setExpanded] = useState(false);
  const [showLyrics, setShowLyrics] = useState(false);

  if (!current) return null;

  const total = duration || current.duration_seconds || 0;
  const seekValue = total > 0 ? Math.min(currentTime, total) : 0;
  const progress = total > 0 ? (seekValue / total) * 100 : 0;

  return (
    <>
      {/* Expanded full-screen now playing */}
      {expanded && (
        <div className="mobile-now-playing">
          <div className="mobile-np-header">
            <button className="mobile-np-close" onClick={() => setExpanded(false)} aria-label="Collapse">
              ⌄
            </button>
            <span className="mobile-np-title">Now Playing</span>
            <button className="mobile-np-close" onClick={stop} aria-label="Stop">⏹</button>
          </div>

          <div className="mobile-np-artwork">
            {current.album_id ? (
              <Link to={`/albums/${current.album_id}`} onClick={() => setExpanded(false)}>
                <img
                  src={artworkCoverUrl(current.album_id, 300)}
                  alt=""
                  onError={(e) => { (e.currentTarget as HTMLImageElement).style.display = "none"; }}
                />
              </Link>
            ) : (
              <div className="mobile-np-artwork-placeholder">♪</div>
            )}
          </div>

          <div className="mobile-np-info">
            <span className="mobile-np-track-title">{current.title}</span>
            {current.artist_id ? (
              <Link to={`/artists/${current.artist_id}`} className="mobile-np-artist" onClick={() => setExpanded(false)}>
                {current.artist ?? ""}
              </Link>
            ) : (
              <span className="mobile-np-artist">{current.artist ?? ""}</span>
            )}
            {current.album_id && (
              <Link to={`/albums/${current.album_id}`} className="mobile-np-album" onClick={() => setExpanded(false)}>
                {current.album ?? ""}
              </Link>
            )}
          </div>

          <div className="mobile-np-seek">
            <span className="mobile-np-time">{formatTime(seekValue)}</span>
            <input
              type="range"
              min={0}
              max={total || 0}
              step={0.1}
              value={seekValue}
              onChange={(e) => seek(Number(e.target.value))}
              className="seek-bar mobile-seek"
              aria-label="Seek"
            />
            <span className="mobile-np-time">{formatTime(total)}</span>
          </div>

          <div className="mobile-np-controls">
            <button
              onClick={toggleShuffle}
              className={`mobile-np-btn${shuffle ? " active" : ""}`}
              aria-label="Shuffle"
            >
              ⤮
            </button>
            <button onClick={previous} className="mobile-np-btn" aria-label="Previous">⏮</button>
            <button onClick={toggle} className="mobile-np-play" aria-label="Play/Pause">
              {isPlaying ? "⏸" : "▶"}
            </button>
            <button onClick={next} className="mobile-np-btn" aria-label="Next">⏭</button>
            <button
              onClick={cycleRepeat}
              className={`mobile-np-btn${repeat !== "off" ? " active" : ""}`}
              aria-label="Repeat"
            >
              {repeat === "one" ? "🔂" : "🔁"}
            </button>
          </div>

          <div className="mobile-np-extra">
            <button
              onClick={() => setShowLyrics(!showLyrics)}
              className={`mobile-np-extra-btn${showLyrics ? " active" : ""}`}
            >
              ♪ Lyrics
            </button>
            {current.track_id && <AddToPlaylistMenu trackId={current.track_id} />}
            <button
              onClick={cycleReplayGain}
              className={`mobile-np-extra-btn${replayGainMode !== "off" ? " active" : ""}`}
            >
              RG: {replayGainMode}
            </button>
            <select
              className="quality-select mobile-quality"
              value={quality}
              onChange={(e) => setQuality(e.target.value as StreamQuality)}
              aria-label="Stream quality"
            >
              <option value="original">Original</option>
              <option value="opus160">Opus 160</option>
              <option value="opus128">Opus 128</option>
              <option value="opus96">Opus 96</option>
              <option value="opus64">Opus 64</option>
            </select>
            {isRemote && <span className="mobile-np-remote">🌐 Remote</span>}
          </div>

          {showLyrics && (
            <div className="mobile-np-lyrics">
              <LyricsView
                audioFileId={current.audio_file_id ?? null}
                currentTime={currentTime}
                isPlaying={isPlaying}
                onSeek={seek}
              />
            </div>
          )}

          <div className="mobile-np-bottom">
            <div className="mobile-np-volume">
              <span>🔊</span>
              <input
                type="range"
                min={0}
                max={1}
                step={0.01}
                value={volume}
                onChange={(e) => setVolume(Number(e.target.value))}
                className="volume-bar"
                aria-label="Volume"
              />
            </div>
          </div>
        </div>
      )}

      {/* Compact mini player */}
      <div className="mobile-mini-player" onClick={() => setExpanded(true)}>
        <div className="mobile-mini-progress" style={{ width: `${progress}%` }} />
        {current.album_id && (
          <img
            src={artworkCoverUrl(current.album_id, 48)}
            alt=""
            className="mobile-mini-cover"
            onError={(e) => { (e.currentTarget as HTMLImageElement).style.display = "none"; }}
          />
        )}
        <div className="mobile-mini-info">
          <span className="mobile-mini-title">{current.title}</span>
          <span className="mobile-mini-artist">{current.artist ?? ""}</span>
        </div>
        <button
          className="mobile-mini-btn"
          onClick={(e) => { e.stopPropagation(); toggle(); }}
          aria-label="Play/Pause"
        >
          {isPlaying ? "⏸" : "▶"}
        </button>
        <button
          className="mobile-mini-btn"
          onClick={(e) => { e.stopPropagation(); next(); }}
          aria-label="Next"
        >
          ⏭
        </button>
      </div>
    </>
  );
}
