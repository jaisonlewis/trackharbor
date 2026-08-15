/**
 * RadioPage — Web Library Radio UI (W5).
 *
 * Natural-language play/search field, station chips, endless queue,
 * station explanation, like / less-like-this / more-like-this feedback,
 * and saved smart stations persisted to localStorage.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { getRadioSession, radioFeedback, radioNext, radioPlay } from "../api";
import type { RadioPlayResponse, ScoredTrack } from "../api/types";
import { usePlayer } from "../context/PlayerContext";

const QUICK_STATIONS = [
  "Sad Music",
  "Party Music",
  "90s Rock",
  "New Wave",
  "Chill",
];

const SAVED_KEY = "trackharbor:saved-stations";
const REFILL_THRESHOLD = 3;
const NEXT_BATCH = 10;

interface SavedStation {
  query: string;
  savedAt: number;
}

function loadSavedStations(): SavedStation[] {
  try {
    const raw = localStorage.getItem(SAVED_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as SavedStation[];
    if (!Array.isArray(parsed)) return [];
    return parsed;
  } catch {
    return [];
  }
}

function persistSavedStations(stations: SavedStation[]): void {
  try {
    localStorage.setItem(SAVED_KEY, JSON.stringify(stations));
  } catch {
    // ignore storage errors
  }
}

export default function RadioPage() {
  const { playTrack } = usePlayer();
  const [searchParams] = useSearchParams();

  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [refilling, setRefilling] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [session, setSession] = useState<RadioPlayResponse | null>(null);
  const [queue, setQueue] = useState<ScoredTrack[]>([]);
  const [explanation, setExplanation] = useState<string>("");

  const [liked, setLiked] = useState<Set<number>>(new Set());
  const [disliked, setDisliked] = useState<Set<number>>(new Set());
  const [feedbackBusy, setFeedbackBusy] = useState<number | null>(null);

  const [savedStations, setSavedStations] = useState<SavedStation[]>([]);

  // Load saved stations on mount.
  useEffect(() => {
    setSavedStations(loadSavedStations());
  }, []);

  // Auto-start station from URL query param (e.g. /radio?q=sad+music).
  useEffect(() => {
    const q = searchParams.get("q");
    if (q) {
      setQuery(q);
      startStation(q);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  const startStation = useCallback(
    async (q: string) => {
      const trimmed = q.trim();
      if (!trimmed) return;
      setLoading(true);
      setError(null);
      setLiked(new Set());
      setDisliked(new Set());
      try {
        const resp = await radioPlay(trimmed);
        setSession(resp);
        setQueue(resp.queue);
        // Build a human-readable explanation from the parsed query
        const pq = resp.parsed_query as Record<string, unknown>;
        const parts: string[] = [];
        if (pq.decade) parts.push(`${pq.decade}s`);
        if (Array.isArray(pq.genres) && pq.genres.length) parts.push(pq.genres.join(", "));
        if (Array.isArray(pq.moods) && pq.moods.length) parts.push(pq.moods.join(", "));
        if (Array.isArray(pq.styles) && pq.styles.length) parts.push(pq.styles.join(", "));
        if (Array.isArray(pq.artist_include) && pq.artist_include.length) parts.push(`by ${pq.artist_include.join(", ")}`);
        if (pq.party_min) parts.push("party");
        if (pq.danceability_min) parts.push("danceable");
        setExplanation(parts.length ? `Matching: ${parts.join(" · ")}` : "Mixed from your library");
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to start radio station");
        setSession(null);
        setQueue([]);
        setExplanation("");
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  const refillQueue = useCallback(
    async (sessionId: string) => {
      setRefilling(true);
      try {
        const resp = await radioNext(sessionId, NEXT_BATCH);
        setQueue((prev) => [...prev, ...resp.tracks]);
      } catch (err) {
        // Non-fatal: queue refill failure shouldn't kill the station.
        setError(err instanceof Error ? err.message : "Failed to refill queue");
      } finally {
        setRefilling(false);
      }
    },
    [],
  );

  // Endless queue: refill is triggered when a track near the end is played
  // (see ensureRefill / handlePlayTrack) and via the manual "Fetch more" button.
  const ensureRefill = useCallback(
    (remaining: number) => {
      if (!session) return;
      if (remaining <= REFILL_THRESHOLD && !refilling) {
        void refillQueue(session.session_id);
      }
    },
    [session, refilling, refillQueue],
  );

  const handleFeedback = useCallback(
    async (
      trackId: number,
      kind: "like" | "less_like_this" | "more_like_this",
    ) => {
      if (!session) return;
      setFeedbackBusy(trackId);
      try {
        await radioFeedback(session.session_id, trackId, kind);
        if (kind === "like") {
          setLiked((prev) => new Set(prev).add(trackId));
        } else if (kind === "less_like_this") {
          setDisliked((prev) => new Set(prev).add(trackId));
        } else if (kind === "more_like_this") {
          // Refresh session queue with more like-this tracks.
          const refreshed = await getRadioSession(session.session_id);
          setQueue(refreshed.queue);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Feedback failed");
      } finally {
        setFeedbackBusy(null);
      }
    },
    [session],
  );

  const handlePlayTrack = useCallback(
    (track: ScoredTrack, index: number) => {
      // ScoredTrack has all fields needed for playback (audio_file_id, title, etc.)
      playTrack(track as unknown as import("../api/types").TrackDetail);
      // Refill when approaching the end of the queue.
      ensureRefill(queue.length - (index + 1));
    },
    [playTrack, ensureRefill, queue.length],
  );

  const saveCurrentStation = useCallback(() => {
    if (!query.trim()) return;
    const q = query.trim();
    setSavedStations((prev) => {
      if (prev.some((s) => s.query === q)) return prev;
      const next = [...prev, { query: q, savedAt: Date.now() }];
      persistSavedStations(next);
      return next;
    });
  }, [query]);

  const removeSavedStation = useCallback((q: string) => {
    setSavedStations((prev) => {
      const next = prev.filter((s) => s.query !== q);
      persistSavedStations(next);
      return next;
    });
  }, []);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void startStation(query);
  };

  const remaining = useMemo(() => queue.length, [queue.length]);

  return (
    <div className="page radio-page">
      <h1>Radio</h1>

      <form onSubmit={handleSubmit} className="radio-form">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Play sad music, 90s punk, chill vibes…"
          className="radio-input"
          aria-label="Radio query"
        />
        <button type="submit" disabled={loading || !query.trim()}>
          {loading ? "Starting…" : "Play"}
        </button>
        {query.trim() && (
          <button
            type="button"
            onClick={saveCurrentStation}
            className="save-station-btn"
            title="Save this station"
          >
            + Save
          </button>
        )}
      </form>

      <div className="station-chips">
        {QUICK_STATIONS.map((chip) => (
          <button
            key={chip}
            type="button"
            className="station-chip"
            onClick={() => {
              setQuery(chip);
              void startStation(chip);
            }}
            disabled={loading}
          >
            {chip}
          </button>
        ))}
      </div>

      {savedStations.length > 0 && (
        <div className="saved-stations">
          <h2>Saved Stations</h2>
          <div className="station-chips">
            {savedStations.map((s) => (
              <span key={s.query} className="saved-station-chip-wrap">
                <button
                  type="button"
                  className="station-chip saved"
                  onClick={() => {
                    setQuery(s.query);
                    void startStation(s.query);
                  }}
                  disabled={loading}
                >
                  {s.query}
                </button>
                <button
                  type="button"
                  className="remove-station-btn"
                  onClick={() => removeSavedStation(s.query)}
                  title="Remove saved station"
                  aria-label={`Remove ${s.query}`}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        </div>
      )}

      {error && <p className="error">{error}</p>}

      {explanation && (
        <div className="radio-explanation">
          <h2>About this station</h2>
          <p>{explanation}</p>
        </div>
      )}

      {loading && !session && <p className="loading">Starting radio station…</p>}

      {session && queue.length > 0 && (
        <div className="radio-queue">
          <h2>Up Next {refilling && <span className="refill-note">(fetching more…)</span>}</h2>
          {queue.map((track, index) => (
            <div key={`${track.track_id}-${index}`} className="radio-track">
              <div className="radio-track-info">
                <span className="radio-track-title">{track.title}</span>
                <span className="radio-track-artist">
                  {track.artist ?? "Unknown artist"}
                  {track.album ? ` — ${track.album}` : ""}
                </span>
              </div>
              <div className="radio-track-actions">
                <button
                  type="button"
                  className="play-btn"
                  onClick={() => handlePlayTrack(track, index)}
                  title="Play"
                  aria-label="Play"
                >
                  ▶
                </button>
                <button
                  type="button"
                  className="radio-feedback-btn"
                  onClick={() => handleFeedback(track.track_id, "like")}
                  disabled={feedbackBusy === track.track_id}
                  title="Like"
                  aria-label="Like"
                  data-active={liked.has(track.track_id)}
                >
                  👍
                </button>
                <button
                  type="button"
                  className="radio-feedback-btn"
                  onClick={() => handleFeedback(track.track_id, "less_like_this")}
                  disabled={feedbackBusy === track.track_id}
                  title="Less like this"
                  aria-label="Less like this"
                  data-active={disliked.has(track.track_id)}
                >
                  👎
                </button>
                <button
                  type="button"
                  className="radio-feedback-btn more-like"
                  onClick={() => handleFeedback(track.track_id, "more_like_this")}
                  disabled={feedbackBusy === track.track_id}
                  title="Play more like this"
                  aria-label="Play more like this"
                >
                  More like this
                </button>
              </div>
            </div>
          ))}
          {remaining <= REFILL_THRESHOLD && (
            <button
              type="button"
              className="load-more-btn"
              onClick={() => session && void refillQueue(session.session_id)}
              disabled={refilling}
            >
              {refilling ? "Fetching more…" : "Fetch more tracks"}
            </button>
          )}
        </div>
      )}

      {session && queue.length === 0 && !loading && (
        <p className="empty">No tracks in this station. Try a different query.</p>
      )}
    </div>
  );
}
