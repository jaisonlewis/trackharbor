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

export default function PlayerBar() {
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
    gapless,
    replayGainMode,
    replayGainDb,
    toggle,
    stop,
    next,
    previous,
    seek,
    setVolume,
    toggleShuffle,
    cycleRepeat,
    setQuality,
    toggleGapless,
    cycleReplayGain,
  } = usePlayer();

  const [showLyrics, setShowLyrics] = useState(false);

  if (!current) return null;

  const total = duration || current.duration_seconds || 0;
  const seekValue = total > 0 ? Math.min(currentTime, total) : 0;

  return (
    <>
      {showLyrics && (
        <div className="lyrics-panel-overlay" onClick={() => setShowLyrics(false)} />
      )}
      {showLyrics && (
        <div className="lyrics-panel">
          <div className="lyrics-panel-header">
            <span className="lyrics-panel-title">Lyrics — {current.title}</span>
            <button
              className="lyrics-panel-close"
              onClick={() => setShowLyrics(false)}
              aria-label="Close lyrics"
              title="Close lyrics"
            >
              ✕
            </button>
          </div>
          <LyricsView
            audioFileId={current.audio_file_id ?? null}
            currentTime={currentTime}
            isPlaying={isPlaying}
            onSeek={seek}
          />
        </div>
      )}
      <div className="player-bar">
        <div className="player-info">
          {current.album_id && (
            <Link to={`/albums/${current.album_id}`}>
              <img
                src={artworkCoverUrl(current.album_id, 48)}
                alt=""
                className="player-cover"
                onError={(e) => {
                  (e.currentTarget as HTMLImageElement).style.display = "none";
                }}
              />
            </Link>
          )}
          <div className="player-info-text">
            <span className="player-title">{current.title}</span>
            {current.artist_id ? (
              <Link to={`/artists/${current.artist_id}`} className="player-artist">
                {current.artist ?? ""}
              </Link>
            ) : (
              <span className="player-artist">{current.artist ?? ""}</span>
            )}
          </div>
        </div>

        <div className="player-center">
          <div className="player-controls">
            <button
              onClick={toggleShuffle}
              className={`player-btn small${shuffle ? " active" : ""}`}
              title="Shuffle"
              aria-label="Shuffle"
            >
              ⤮
            </button>
            <button onClick={previous} className="player-btn" title="Previous" aria-label="Previous">
              ⏮
            </button>
            <button onClick={toggle} className="player-btn" title="Play/Pause" aria-label="Play/Pause">
              {isPlaying ? "⏸" : "▶"}
            </button>
            <button onClick={next} className="player-btn" title="Next" aria-label="Next">
              ⏭
            </button>
            <button
              onClick={cycleRepeat}
              className={`player-btn small${repeat !== "off" ? " active" : ""}`}
              title={`Repeat: ${repeat}`}
              aria-label="Repeat"
            >
              {repeat === "one" ? "🔂" : "🔁"}
            </button>
            <button onClick={stop} className="player-btn small" title="Stop" aria-label="Stop">
              ⏹
            </button>
          </div>

          <div className="player-seek">
            <span className="player-time">{formatTime(seekValue)}</span>
            <input
              type="range"
              min={0}
              max={total || 0}
              step={0.1}
              value={seekValue}
              onChange={(e) => seek(Number(e.target.value))}
              className="seek-bar"
              aria-label="Seek"
            />
            <span className="player-time">{formatTime(total)}</span>
          </div>
        </div>

        <div className="player-right">
          {isRemote && (
            <span className="remote-indicator" title="Remote connection — using transcoded stream">
              🌐 Remote
            </span>
          )}
          <button
            onClick={() => setShowLyrics((v) => !v)}
            className={`player-toggle-btn${showLyrics ? " active" : ""}`}
            title="Show/hide lyrics"
            aria-label="Toggle lyrics"
          >
            ♪ Lyrics
          </button>
          {current.track_id && <AddToPlaylistMenu trackId={current.track_id} />}
          <div className="player-toggle-group">
            <button
              onClick={toggleGapless}
              className={`player-toggle-btn${gapless ? " active" : ""}`}
              title={`Gapless playback: ${gapless ? "on" : "off"} (disabled during shuffle)`}
              aria-label="Toggle gapless playback"
            >
              ⟿ Gapless
            </button>
          </div>
          <div className="player-toggle-group">
            <button
              onClick={cycleReplayGain}
              className={`player-toggle-btn${replayGainMode !== "off" ? " active" : ""}`}
              title={`ReplayGain: ${replayGainMode}`}
              aria-label="Cycle ReplayGain mode"
            >
              RG: {replayGainMode}
            </button>
            {replayGainMode !== "off" && replayGainDb != null && (
              <span className="replaygain-value" title="Gain being applied">
                {replayGainDb > 0 ? "+" : ""}
                {replayGainDb.toFixed(1)} dB
              </span>
            )}
          </div>
          <select
            className="quality-select"
            value={quality}
            onChange={(e) => setQuality(e.target.value as StreamQuality)}
            title="Stream quality"
            aria-label="Stream quality"
          >
            <option value="original">Original</option>
            <option value="opus160">Opus 160</option>
            <option value="opus128">Opus 128</option>
            <option value="opus96">Opus 96</option>
            <option value="opus64">Opus 64</option>
          </select>
          <div className="player-volume">
            <span className="volume-icon">🔊</span>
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
    </>
  );
}
