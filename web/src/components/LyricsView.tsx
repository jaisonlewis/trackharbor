/**
 * LyricsView — displays plain or line-synchronized lyrics for the current track.
 *
 * Accepts the current playback position as a prop so it can highlight the
 * active lyric line, auto-scroll to it, and support click-to-seek. A manual
 * offset slider lets the user nudge sync times forward/backward in seconds.
 */
import type { CSSProperties } from "react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fetchLyrics, getLyrics } from "../api";
import type { Lyrics, LyricLine, LyricWord } from "../api/types";

interface LyricsViewProps {
  audioFileId: number | null;
  currentTime: number;
  isPlaying: boolean;
  onSeek?: (time: number) => void;
}

interface FetchResult {
  audio_file_id: number;
  fetched: boolean;
  lyrics: Lyrics | null;
  error: string | null;
}

/** Maximum magnitude (seconds) for the manual offset slider. */
const OFFSET_MAX = 5;
/** Slider step in seconds. */
const OFFSET_STEP = 0.1;

export default function LyricsView({
  audioFileId,
  currentTime,
  isPlaying,
  onSeek,
}: LyricsViewProps) {
  const [lyrics, setLyrics] = useState<Lyrics | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [fetching, setFetching] = useState(false);
  const [offset, setOffset] = useState(0);
  const [fullscreen, setFullscreen] = useState(false);

  const lineRefs = useRef<Array<HTMLLIElement | null>>([]);
  const scrollContainerRef = useRef<HTMLDivElement | null>(null);

  // (Re)load lyrics whenever the audio file changes.
  useEffect(() => {
    setLyrics(null);
    setError(null);
    setNotFound(false);
    setOffset(0);

    if (audioFileId == null) return;

    setLoading(true);
    getLyrics(audioFileId)
      .then((data) => {
        setLyrics(data);
        setNotFound(false);
      })
      .catch((e: unknown) => {
        const status = (e as { status?: number })?.status;
        if (status === 404) {
          // No lyrics stored — auto-fetch from LRCLIB.
          setNotFound(true);
          handleFetch(audioFileId);
        } else {
          setError(e instanceof Error ? e.message : "Failed to load lyrics");
        }
      })
      .finally(() => setLoading(false));
  }, [audioFileId]);

  /**
   * Index of the line that should be highlighted for the current playback
   * position. We pick the last timed line whose (time + offset) is at or
   * before currentTime. Lines with time=null are skipped.
   */
  const activeIndex = useMemo(() => {
    if (!lyrics || !lyrics.synced) return -1;
    const adjusted = currentTime - offset;
    let idx = -1;
    for (let i = 0; i < lyrics.lines.length; i++) {
      const t = lyrics.lines[i].time;
      if (t == null) continue;
      if (t <= adjusted) idx = i;
      else break;
    }
    return idx;
  }, [lyrics, currentTime, offset]);

  /**
   * S4: Word-level sync — index of the active word within the active line,
   * plus the fractional progress (0..1) between the active word and the next
   * word. This enables progressive karaoke-style fill highlighting where the
   * active word is partially filled based on how far through it we are.
   */
  const activeWordInfo = useMemo(() => {
    if (!lyrics || !lyrics.synced || lyrics.sync_mode !== "word") {
      return { wordIndex: -1, fillFraction: 0 };
    }
    if (activeIndex < 0) return { wordIndex: -1, fillFraction: 0 };
    const line = lyrics.lines[activeIndex];
    if (!line.words || line.words.length === 0) return { wordIndex: -1, fillFraction: 0 };
    const adjusted = currentTime - offset;
    let wIdx = -1;
    for (let i = 0; i < line.words.length; i++) {
      const t = line.words[i].time;
      if (t == null) continue;
      if (t <= adjusted) wIdx = i;
      else break;
    }
    // Compute fill fraction: how far between the active word's start time
    // and the next word's start time (or the next line's start time).
    let fillFraction = 0;
    if (wIdx >= 0 && wIdx < line.words.length - 1) {
      const currentWordTime = line.words[wIdx].time;
      const nextWordTime = line.words[wIdx + 1].time;
      if (currentWordTime != null && nextWordTime != null) {
        const wordDuration = nextWordTime - currentWordTime;
        if (wordDuration > 0) {
          fillFraction = Math.min(1, (adjusted - currentWordTime) / wordDuration);
        }
      }
    } else if (wIdx === line.words.length - 1) {
      // Last word in the line — fill based on time until the next line.
      const currentWordTime = line.words[wIdx].time;
      const nextLineTime = activeIndex < lyrics.lines.length - 1
        ? lyrics.lines[activeIndex + 1].time
        : null;
      if (currentWordTime != null && nextLineTime != null) {
        const wordDuration = nextLineTime - currentWordTime;
        if (wordDuration > 0) {
          fillFraction = Math.min(1, (adjusted - currentWordTime) / wordDuration);
        }
      } else {
        fillFraction = 1; // last word, no next line — fully filled
      }
    }
    return { wordIndex: wIdx, fillFraction };
  }, [lyrics, activeIndex, currentTime, offset]);

  // Auto-scroll the active line into view (only while playing so manual
  // scrolling is not interrupted when paused).
  useEffect(() => {
    if (activeIndex < 0 || !isPlaying) return;
    const el = lineRefs.current[activeIndex];
    const container = scrollContainerRef.current;
    if (!el || !container) return;
    const elTop = el.offsetTop - container.offsetTop;
    const target = elTop - container.clientHeight / 2 + el.clientHeight / 2;
    container.scrollTo({ top: target, behavior: "smooth" });
  }, [activeIndex, isPlaying]);

  const handleFetch = useCallback(async (fileId?: number) => {
    const id = fileId ?? audioFileId;
    if (id == null) return;
    setFetching(true);
    setError(null);
    try {
      const result: FetchResult = await fetchLyrics(id);
      if (result.fetched && result.lyrics) {
        setLyrics(result.lyrics);
        setNotFound(false);
      } else {
        setError(result.error ?? "No lyrics found on LRCLIB");
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to fetch lyrics");
    } finally {
      setFetching(false);
    }
  }, [audioFileId]);

  const handleLineClick = useCallback(
    (line: LyricLine) => {
      if (!onSeek || line.time == null) return;
      onSeek(line.time + offset);
    },
    [onSeek, offset],
  );

  // --- Empty state: no track selected ---
  if (audioFileId == null) {
    return (
      <div className="lyrics-view lyrics-empty">
        <p>Play a track to see lyrics</p>
      </div>
    );
  }

  // --- Loading state ---
  if (loading) {
    return (
      <div className="lyrics-view">
        <div className="loading">Loading lyrics…</div>
      </div>
    );
  }

  // --- Error state ---
  if (error) {
    return (
      <div className="lyrics-view">
        <div className="error">{error}</div>
        {notFound && (
          <button onClick={() => handleFetch()} disabled={fetching} className="lyrics-fetch-btn">
            {fetching ? "Fetching…" : "Fetch from LRCLIB"}
          </button>
        )}
      </div>
    );
  }

  // --- No lyrics found (auto-fetch in progress or failed) ---
  if (notFound || !lyrics) {
    return (
      <div className="lyrics-view lyrics-empty">
        {fetching ? (
          <p>Fetching lyrics from LRCLIB…</p>
        ) : (
          <>
            <p>No lyrics found</p>
            <button onClick={() => handleFetch()} disabled={fetching} className="lyrics-fetch-btn">
              {fetching ? "Fetching…" : "Retry fetch from LRCLIB"}
            </button>
          </>
        )}
      </div>
    );
  }

  const sourceLabel = lyrics.source ? `Source: ${lyrics.source}` : "Source: manual";

  const containerClass = fullscreen
    ? "lyrics-view lyrics-fullscreen"
    : "lyrics-view";

  return (
    <div className={containerClass}>
      <div className="lyrics-header">
        <span className="lyrics-source">{sourceLabel}</span>
        <div className="lyrics-controls">
          {lyrics.synced && (
            <label className="lyrics-offset">
              <span className="lyrics-offset-label">
                Offset: {offset > 0 ? "+" : ""}
                {offset.toFixed(1)}s
              </span>
              <input
                type="range"
                min={-OFFSET_MAX}
                max={OFFSET_MAX}
                step={OFFSET_STEP}
                value={offset}
                onChange={(e) => setOffset(parseFloat(e.target.value))}
                className="lyrics-offset-slider"
              />
            </label>
          )}
          <button
            onClick={() => setFullscreen((f) => !f)}
            className="lyrics-fullscreen-btn"
            title={fullscreen ? "Exit fullscreen" : "Fullscreen"}
          >
            {fullscreen ? "⤡" : "⤢"}
          </button>
        </div>
      </div>

      {fullscreen && (
        <button
          onClick={() => setFullscreen(false)}
          className="lyrics-fullscreen-exit"
          title="Exit fullscreen"
        >
          ✕
        </button>
      )}

      <div className="lyrics-scroll" ref={scrollContainerRef}>
        {lyrics.synced ? (
          <ol className="lyrics-synced">
            {lyrics.lines.map((line, i) => {
              const isActive = i === activeIndex;
              const isPast = line.time != null && i < activeIndex;
              const isUntimed = line.time == null;
              const clickable = !!onSeek && line.time != null;
              const voiceClass = line.voice && line.voice !== "lead" ? `lyric-voice-${line.voice}` : "";
              const className = [
                "lyric-line",
                isActive ? "lyric-line-active" : "",
                isPast ? "lyric-line-past" : "",
                isUntimed ? "lyric-line-untimed" : "",
                clickable ? "lyric-line-clickable" : "",
                voiceClass,
              ]
                .filter(Boolean)
                .join(" ");
              return (
                <li
                  key={i}
                  ref={(el) => {
                    lineRefs.current[i] = el;
                  }}
                  className={className}
                  onClick={() => handleLineClick(line)}
                >
                  {line.voice && line.voice !== "lead" && (
                    <span className="lyric-voice-label">{line.voice}</span>
                  )}
                  {line.words && line.words.length > 0 && lyrics.sync_mode === "word" ? (
                    // S4/S10: progressive word-level karaoke highlighting.
                    // The active word is rendered with a gradient fill that
                    // progresses from left to right based on the current
                    // playback position within the word's time span.
                    <span className="lyric-words">
                      {line.words.map((word: LyricWord, wi: number) => {
                        const wordActive = isActive && wi === activeWordInfo.wordIndex;
                        const wordPast = isActive && wi < activeWordInfo.wordIndex;
                        const wordClass = [
                          "lyric-word",
                          wordActive ? "lyric-word-active" : "",
                          wordPast ? "lyric-word-past" : "",
                        ]
                          .filter(Boolean)
                          .join(" ");
                        // Progressive fill: apply a CSS custom property for
                        // the fill percentage so the stylesheet can render
                        // a gradient clip on the active word.
                        const fillStyle = wordActive
                          ? { "--karaoke-fill": `${Math.round(activeWordInfo.fillFraction * 100)}%` } as CSSProperties
                          : undefined;
                        return (
                          <span key={wi} className={wordClass} style={fillStyle}>
                            {word.text}{" "}
                          </span>
                        );
                      })}
                    </span>
                  ) : (
                    line.text || "♪"
                  )}
                </li>
              );
            })}
          </ol>
        ) : (
          <pre className="lyrics-plain">{lyrics.lines.map((l) => l.text).join("\n")}</pre>
        )}
      </div>
    </div>
  );
}
