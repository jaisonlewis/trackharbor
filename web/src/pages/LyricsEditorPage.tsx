/**
 * LyricsEditorPage — timeline-based lyrics editor.
 *
 * Lets the user search for a track, load its lyrics, and edit line-level
 * and word-level timestamps with a live playback preview. Features:
 * - Waveform-style timeline visualization with click-to-seek.
 * - Timeline scrubbing via a progress bar.
 * - Per-line timestamp editing (click to set from current position).
 * - Per-word timestamp editing (word-level sync mode).
 * - Voice track selector for overlapping vocal lines (duets, backing).
 * - Live LRC preview.
 * - Forced alignment trigger (POST /lyrics/{id}/align).
 *
 * Saves the full structured lyrics model via POST /api/v1/lyrics/{audio_file_id}.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import {
  alignLyrics,
  getLyrics,
  getLyricsLrc,
  getTrack,
  saveLyricsFull,
  search,
  streamUrl,
} from "../api";
import type { Lyrics, LyricLine, TrackSummary } from "../api/types";

/** A single editable lyric line with timestamp and word-level data. */
interface EditableLine {
  text: string;
  time: number | null;
  voice: string;
  words: EditableWord[];
}

/** A single editable word with a timestamp. */
interface EditableWord {
  text: string;
  time: number | null;
}

/** Convert seconds to LRC timestamp format [mm:ss.xx]. */
function toLrcTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  const cs = Math.floor((seconds % 1) * 100);
  return `${m.toString().padStart(2, "0")}:${s.toString().padStart(2, "0")}.${cs.toString().padStart(2, "0")}`;
}

/** Format seconds as m:ss for display. */
function formatTime(seconds: number): string {
  if (!seconds || !isFinite(seconds)) return "--:--";
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

export default function LyricsEditorPage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<TrackSummary[]>([]);
  const [searching, setSearching] = useState(false);
  const [selectedTrack, setSelectedTrack] = useState<TrackSummary | null>(null);

  const handleSearch = useCallback(() => {
    if (!query.trim()) return;
    setSearching(true);
    search(query)
      .then((res) => setResults(res.tracks))
      .catch(() => setResults([]))
      .finally(() => setSearching(false));
  }, [query]);

  return (
    <div className="page lyrics-editor-page">
      <h1>Lyrics Editor</h1>
      <p className="meta">
        Search for a track to edit its lyrics timing with a live preview.
      </p>
      <div className="search-form">
        <input
          className="search-input"
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search by track, album, or artist"
          onKeyDown={(e) => {
            if (e.key === "Enter") handleSearch();
          }}
        />
        <button onClick={handleSearch} disabled={searching}>
          {searching ? "Searching…" : "Search"}
        </button>
      </div>
      {results.length > 0 && (
        <div className="lyrics-search-results">
          {results.map((track) => (
            <button
              key={track.track_id}
              className={`result-item${selectedTrack?.track_id === track.track_id ? " active" : ""}`}
              onClick={() => setSelectedTrack(track)}
            >
              {track.title} — {track.artist ?? "Unknown"}
            </button>
          ))}
        </div>
      )}
      {selectedTrack && <TimelineEditor track={selectedTrack} />}
    </div>
  );
}

function TimelineEditor({ track }: { track: TrackSummary }) {
  const [audioFileId, setAudioFileId] = useState<number | null>(null);
  const [lines, setLines] = useState<EditableLine[]>([]);
  const [originalSynced, setOriginalSynced] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [showLrc, setShowLrc] = useState(false);
  const [lrcText, setLrcText] = useState("");
  const [aligning, setAligning] = useState(false);
  const [expandedLine, setExpandedLine] = useState<number | null>(null);

  // Local playback for preview.
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);

  // Load track details and lyrics on selection.
  useEffect(() => {
    setLoading(true);
    setError(null);
    setMessage(null);
    setLines([]);
    setOriginalSynced(false);
    setLrcText("");
    setShowLrc(false);
    setExpandedLine(null);

    getTrack(track.track_id)
      .then((detail) => {
        setAudioFileId(detail.audio_file_id);
        if (detail.audio_file_id != null) {
          return getLyrics(detail.audio_file_id);
        }
        return null;
      })
      .then((data: Lyrics | null) => {
        if (data) {
          setOriginalSynced(data.synced);
          setLines(
            data.lines.map((l: LyricLine) => ({
              text: l.text,
              time: l.time,
              voice: l.voice ?? "lead",
              words: (l.words ?? []).map((w) => ({ text: w.text, time: w.time })),
            })),
          );
        } else {
          setLines([{ text: "", time: null, voice: "lead", words: [] }]);
        }
      })
      .catch((e: unknown) => {
        const status = (e as { status?: number })?.status;
        if (status !== 404) {
          setError(e instanceof Error ? e.message : "Failed to load lyrics");
        } else {
          setLines([{ text: "", time: null, voice: "lead", words: [] }]);
        }
      })
      .finally(() => setLoading(false));
  }, [track]);

  // Set up the preview audio element when audioFileId is known.
  useEffect(() => {
    if (audioFileId == null) return;
    const audio = new Audio();
    audio.preload = "metadata";
    audio.src = streamUrl(audioFileId);
    audioRef.current = audio;
    audio.addEventListener("timeupdate", () => setCurrentTime(audio.currentTime));
    audio.addEventListener("loadedmetadata", () => setDuration(audio.duration || 0));
    audio.addEventListener("durationchange", () => setDuration(audio.duration || 0));
    audio.addEventListener("play", () => setIsPlaying(true));
    audio.addEventListener("pause", () => setIsPlaying(false));
    audio.addEventListener("ended", () => setIsPlaying(false));
    return () => {
      audio.pause();
      audio.src = "";
      audioRef.current = null;
    };
  }, [audioFileId]);

  const handlePlayPause = useCallback(() => {
    const audio = audioRef.current;
    if (!audio) return;
    if (audio.paused) void audio.play().catch(() => {});
    else audio.pause();
  }, []);

  const handleStop = useCallback(() => {
    const audio = audioRef.current;
    if (!audio) return;
    audio.pause();
    audio.currentTime = 0;
    setCurrentTime(0);
  }, []);

  /** Seek to a specific time by clicking the waveform/timeline. */
  const handleSeek = useCallback((time: number) => {
    const audio = audioRef.current;
    if (!audio) return;
    audio.currentTime = Math.max(0, Math.min(time, duration || 0));
    setCurrentTime(audio.currentTime);
  }, [duration]);

  /** Click a line to set its start time from the current playback position. */
  const handleSetLineTime = useCallback(
    (index: number) => {
      setLines((prev) =>
        prev.map((l, i) =>
          i === index ? { ...l, time: Math.round(currentTime * 100) / 100 } : l,
        ),
      );
    },
    [currentTime],
  );

  /** Update a line's text. */
  const handleLineTextChange = useCallback((index: number, text: string) => {
    setLines((prev) => prev.map((l, i) => (i === index ? { ...l, text } : l)));
  }, []);

  /** Update a line's timestamp from the input field. */
  const handleLineTimeChange = useCallback((index: number, value: string) => {
    const parsed = value.trim() === "" ? null : parseFloat(value);
    const time = parsed != null && !isNaN(parsed) ? Math.max(0, parsed) : null;
    setLines((prev) => prev.map((l, i) => (i === index ? { ...l, time } : l)));
  }, []);

  /** Update a line's voice track (for overlapping vocals / duets). */
  const handleLineVoiceChange = useCallback((index: number, voice: string) => {
    setLines((prev) => prev.map((l, i) => (i === index ? { ...l, voice } : l)));
  }, []);

  /** Add a new blank line after the given index. */
  const handleAddLine = useCallback((index: number) => {
    setLines((prev) => {
      const next = [...prev];
      next.splice(index + 1, 0, { text: "", time: null, voice: "lead", words: [] });
      return next;
    });
  }, []);

  /** Remove a line. */
  const handleRemoveLine = useCallback((index: number) => {
    setLines((prev) => {
      if (prev.length <= 1) return prev;
      return prev.filter((_, i) => i !== index);
    });
  }, []);

  /** Toggle word-level editing for a line. */
  const handleToggleWordEdit = useCallback((index: number) => {
    setExpandedLine((prev) => (prev === index ? null : index));
    setLines((prev) =>
      prev.map((l, i) => {
        if (i !== index) return l;
        // If expanding and no words exist, split the line text into words.
        if (l.words.length === 0 && l.text.trim()) {
          return {
            ...l,
            words: l.text.split(/\s+/).filter(Boolean).map((w) => ({
              text: w,
              time: null,
            })),
          };
        }
        return l;
      }),
    );
  }, []);

  /** Set a word's timestamp from the current playback position. */
  const handleSetWordTime = useCallback(
    (lineIndex: number, wordIndex: number) => {
      setLines((prev) =>
        prev.map((l, i) =>
          i === lineIndex
            ? {
                ...l,
                words: l.words.map((w, wi) =>
                  wi === wordIndex
                    ? { ...w, time: Math.round(currentTime * 100) / 100 }
                    : w,
                ),
              }
            : l,
        ),
      );
    },
    [currentTime],
  );

  /** Update a word's timestamp from the input field. */
  const handleWordTimeChange = useCallback(
    (lineIndex: number, wordIndex: number, value: string) => {
      const parsed = value.trim() === "" ? null : parseFloat(value);
      const time = parsed != null && !isNaN(parsed) ? Math.max(0, parsed) : null;
      setLines((prev) =>
        prev.map((l, i) =>
          i === lineIndex
            ? {
                ...l,
                words: l.words.map((w, wi) =>
                  wi === wordIndex ? { ...w, time } : w,
                ),
              }
            : l,
        ),
      );
    },
    [],
  );

  /** Run forced alignment on the lyrics. */
  const handleAlign = useCallback(() => {
    if (audioFileId == null) return;
    setAligning(true);
    setError(null);
    setMessage(null);
    alignLyrics(audioFileId)
      .then((result) => {
        if (result.aligned && result.lyrics) {
          setLines(
            result.lyrics.lines.map((l: LyricLine) => ({
              text: l.text,
              time: l.time,
              voice: l.voice ?? "lead",
              words: (l.words ?? []).map((w) => ({ text: w.text, time: w.time })),
            })),
          );
          setOriginalSynced(true);
          setMessage(`Forced alignment complete (sync mode: ${result.sync_mode}).`);
        } else {
          setError(result.error ?? "Alignment failed.");
        }
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setAligning(false));
  }, [audioFileId]);

  /** Convert plain lyrics to synced by clearing all timestamps for re-entry. */
  const handleConvertToSynced = useCallback(() => {
    setLines((prev) => prev.map((l) => ({ ...l, time: l.time })));
    setMessage("Lyrics are now editable with timestamps. Click a line to set its start time.");
  }, []);

  /** Save the edited lyrics. */
  const handleSave = useCallback(() => {
    if (audioFileId == null) return;
    setSaving(true);
    setError(null);
    setMessage(null);

    const hasTimestamps = lines.some((l) => l.time != null);
    const hasWordTimestamps = lines.some((l) => l.words.some((w) => w.time != null));
    const syncMode = hasWordTimestamps ? "word" : hasTimestamps ? "line" : "none";
    const lyricsBody: Lyrics = {
      schema: "trackharbor.lyrics/1",
      title: track.title,
      artist: track.artist ?? "",
      duration_seconds: duration > 0 ? duration : null,
      synced: hasTimestamps,
      sync_mode: syncMode as "none" | "line" | "word",
      lines: lines.map((l) => ({
        text: l.text,
        time: l.time,
        voice: l.voice,
        words: l.words.map((w) => ({ text: w.text, time: w.time })),
      })),
      source: "manual",
      provenance: {},
    };

    saveLyricsFull(audioFileId, lyricsBody)
      .then(() => {
        setOriginalSynced(hasTimestamps);
        setMessage("Lyrics saved successfully.");
        if (showLrc) {
          getLyricsLrc(audioFileId)
            .then((res) => setLrcText(res.lrc ?? ""))
            .catch(() => {});
        }
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setSaving(false));
  }, [audioFileId, lines, track, duration, showLrc]);

  /** Load LRC preview from the server. */
  const handleShowLrc = useCallback(() => {
    if (audioFileId == null) return;
    setShowLrc((prev) => {
      const next = !prev;
      if (next) {
        getLyricsLrc(audioFileId)
          .then((res) => setLrcText(res.lrc ?? ""))
          .catch((err: unknown) =>
            setError(err instanceof Error ? err.message : String(err)),
          );
      }
      return next;
    });
  }, [audioFileId]);

  // Build a local LRC preview from the current edits.
  const localLrcPreview = lines
    .filter((l) => l.text.trim() !== "")
    .map((l) => (l.time != null ? `[${toLrcTime(l.time)}]${l.text}` : l.text))
    .join("\n");

  if (loading) return <div className="loading">Loading lyrics…</div>;
  if (audioFileId == null)
    return <div className="empty">This track has no audio file.</div>;

  const hasTimestamps = lines.some((l) => l.time != null);
  const playProgress = duration > 0 ? (currentTime / duration) * 100 : 0;

  return (
    <div className="lyrics-editor-section">
      <h2>{track.title}</h2>
      <p className="meta">{track.artist ?? "Unknown artist"}</p>

      {error && <div className="error">{error}</div>}
      {message && <div className="success">{message}</div>}

      {/* Preview controls with timeline scrubbing */}
      <div className="lyrics-preview-controls">
        <button onClick={handlePlayPause} className="admin-btn" title="Play/Pause preview">
          {isPlaying ? "⏸ Pause" : "▶ Play"}
        </button>
        <button onClick={handleStop} className="admin-btn" title="Stop">
          ⏹ Stop
        </button>
        <span className="player-time">{formatTime(currentTime)}</span>
        <span className="player-time">/ {formatTime(duration)}</span>
        {!originalSynced && !hasTimestamps && (
          <button onClick={handleConvertToSynced} className="admin-btn">
            Convert to Synced
          </button>
        )}
        <button onClick={handleAlign} className="admin-btn" disabled={aligning} title="Run forced alignment">
          {aligning ? "Aligning…" : "⚡ Auto-Align"}
        </button>
      </div>

      {/* Waveform / timeline scrubber */}
      <div
        className="lyrics-waveform"
        onClick={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          const pct = (e.clientX - rect.left) / rect.width;
          handleSeek(pct * duration);
        }}
        title="Click to seek"
      >
        {/* Simulated waveform bars (deterministic, based on track ID) */}
        <div className="waveform-bars">
          {Array.from({ length: 80 }, (_, i) => {
            const seed = (track.track_id * 31 + i * 7) % 100;
            const height = 20 + (seed % 60);
            return (
              <div
                key={i}
                className={`waveform-bar${(i / 80) * 100 < playProgress ? " played" : ""}`}
                style={{ height: `${height}%` }}
              />
            );
          })}
        </div>
        {/* Line markers on the timeline */}
        {lines.map((line, i) => (
          line.time != null && duration > 0 ? (
            <div
              key={i}
              className="waveform-marker"
              style={{ left: `${(line.time / duration) * 100}%` }}
              title={line.text}
              onClick={(e) => {
                e.stopPropagation();
                handleSeek(line.time!);
              }}
            />
          ) : null
        ))}
        {/* Playhead */}
        <div className="waveform-playhead" style={{ left: `${playProgress}%` }} />
      </div>

      {/* Timeline editor */}
      <div className="lyrics-timeline-editor">
        <div className="lyrics-timeline-header">
          <span className="lyrics-col-time">Time</span>
          <span className="lyrics-col-voice">Voice</span>
          <span className="lyrics-col-text">Lyric Line</span>
          <span className="lyrics-col-actions">Actions</span>
        </div>
        {lines.map((line, i) => {
          const isCurrent =
            line.time != null &&
            currentTime >= line.time &&
            (i + 1 >= lines.length ||
              lines[i + 1].time == null ||
              currentTime < (lines[i + 1].time ?? Infinity));
          const isExpanded = expandedLine === i;
          return (
            <div
              key={i}
              className={`lyrics-timeline-row${isCurrent ? " current" : ""}${isExpanded ? " expanded" : ""}`}
            >
              <div className="lyrics-col-time">
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={line.time ?? ""}
                  onChange={(e) => handleLineTimeChange(i, e.target.value)}
                  placeholder="--"
                  className="time-input"
                />
                <button
                  onClick={() => handleSetLineTime(i)}
                  className="set-time-btn"
                  title="Set to current playback position"
                >
                  ⏱
                </button>
              </div>
              <div className="lyrics-col-voice">
                <select
                  value={line.voice}
                  onChange={(e) => handleLineVoiceChange(i, e.target.value)}
                  className="voice-select"
                  title="Vocal track for overlapping lines"
                >
                  <option value="lead">Lead</option>
                  <option value="backing">Backing</option>
                  <option value="duet">Duet</option>
                  <option value="response">Response</option>
                </select>
              </div>
              <div className="lyrics-col-text">
                <input
                  type="text"
                  value={line.text}
                  onChange={(e) => handleLineTextChange(i, e.target.value)}
                  placeholder="Enter lyric line…"
                  className="line-text-input"
                />
                {/* Word-level timing editor (expandable) */}
                {isExpanded && line.words.length > 0 && (
                  <div className="word-timing-editor">
                    {line.words.map((word, wi) => (
                      <div key={wi} className="word-timing-row">
                        <span className="word-text">{word.text}</span>
                        <input
                          type="number"
                          step="0.01"
                          min="0"
                          value={word.time ?? ""}
                          onChange={(e) => handleWordTimeChange(i, wi, e.target.value)}
                          placeholder="--"
                          className="word-time-input"
                        />
                        <button
                          onClick={() => handleSetWordTime(i, wi)}
                          className="set-time-btn"
                          title="Set word time to current position"
                        >
                          ⏱
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <div className="lyrics-col-actions">
                <button
                  onClick={() => handleToggleWordEdit(i)}
                  className="line-action-btn"
                  title={isExpanded ? "Hide word timing" : "Edit word-level timing"}
                >
                  {isExpanded ? "▼" : "▶"}
                </button>
                <button
                  onClick={() => handleAddLine(i)}
                  className="line-action-btn"
                  title="Add line below"
                >
                  ＋
                </button>
                <button
                  onClick={() => handleRemoveLine(i)}
                  className="line-action-btn"
                  title="Remove line"
                  disabled={lines.length <= 1}
                >
                  ✕
                </button>
              </div>
            </div>
          );
        })}
      </div>

      {/* Actions */}
      <div className="lyrics-editor-actions">
        <button className="admin-btn" onClick={handleSave} disabled={saving}>
          {saving ? "Saving…" : "Save Lyrics"}
        </button>
        <button className="admin-btn" onClick={handleShowLrc}>
          {showLrc ? "Hide LRC" : "Show LRC"}
        </button>
      </div>

      {/* LRC preview */}
      {showLrc && (
        <div className="lrc-preview-section">
          <h3>LRC Preview</h3>
          {lrcText ? (
            <>
              <pre className="lrc-preview">{lrcText}</pre>
              <p className="meta">Server-generated LRC (from saved lyrics).</p>
            </>
          ) : (
            <>
              <pre className="lrc-preview">{localLrcPreview}</pre>
              <p className="meta">
                Live preview from current edits. Save to generate server LRC.
              </p>
            </>
          )}
        </div>
      )}
    </div>
  );
}
