import { useCallback, useEffect, useState } from "react";
import {
  fetchLyrics,
  getLyrics,
  getLyricsLrc,
  getTrack,
  saveLyrics,
  search,
} from "../api";
import type { Lyrics, LyricsLrcResponse, TrackSummary } from "../api/types";

export default function LyricsReviewPage() {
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
    <div className="page lyrics-review">
      <h1>Lyrics Review</h1>
      <p className="meta">Search for a track to review and edit its lyrics.</p>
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
      {selectedTrack && <LyricsEditor track={selectedTrack} />}
    </div>
  );
}

function LyricsEditor({ track }: { track: TrackSummary }) {
  const [audioFileId, setAudioFileId] = useState<number | null>(null);
  const [lyrics, setLyrics] = useState<Lyrics | null>(null);
  const [plainText, setPlainText] = useState("");
  const [lrcText, setLrcText] = useState("");
  const [mode, setMode] = useState<"plain" | "synced">("plain");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [fetching, setFetching] = useState(false);

  useEffect(() => {
    setLoading(true);
    setError(null);
    getTrack(track.track_id)
      .then((detail) => {
        setAudioFileId(detail.audio_file_id);
        if (detail.audio_file_id != null) {
          return getLyrics(detail.audio_file_id);
        }
        return null;
      })
      .then((data) => {
        if (data) {
          setLyrics(data);
          setPlainText(data.lines.map((l) => l.text).join("\n"));
        }
      })
      .catch((e: unknown) => {
        const status = (e as { status?: number })?.status;
        if (status !== 404) {
          setError(e instanceof Error ? e.message : "Failed to load lyrics");
        }
      })
      .finally(() => setLoading(false));
  }, [track]);

  const handleSave = useCallback(() => {
    if (audioFileId == null) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    saveLyrics(audioFileId, {
      plain: mode === "plain" ? plainText : undefined,
      lrc: mode === "synced" ? lrcText : undefined,
      locked_by_user: true,
      source: "manual",
    })
      .then(() => setMessage("Lyrics saved (locked by user)."))
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setSaving(false));
  }, [audioFileId, mode, plainText, lrcText]);

  const handleFetch = useCallback(() => {
    if (audioFileId == null) return;
    setFetching(true);
    setError(null);
    setMessage(null);
    fetchLyrics(audioFileId, track.artist ?? undefined, track.title)
      .then((res) => {
        if (res.fetched && res.lyrics) {
          setLyrics(res.lyrics);
          setPlainText(res.lyrics.lines.map((l) => l.text).join("\n"));
          setMessage("Lyrics fetched from LRCLIB.");
        } else {
          setError(res.error ?? "No lyrics found on LRCLIB.");
        }
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setFetching(false));
  }, [audioFileId, track]);

  const handleExportLrc = useCallback(() => {
    if (audioFileId == null) return;
    getLyricsLrc(audioFileId)
      .then((res: LyricsLrcResponse) => {
        const blob = new Blob([res.lrc], { type: "text/plain" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${track.title}.lrc`;
        a.click();
        URL.revokeObjectURL(url);
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      );
  }, [audioFileId, track]);

  if (loading) return <div className="loading">Loading lyrics…</div>;
  if (audioFileId == null)
    return <div className="empty">This track has no audio file.</div>;

  const locked = lyrics?.source === "manual";

  return (
    <div className="lyrics-editor-section">
      <h2>{track.title}</h2>
      <p className="meta">{track.artist ?? "Unknown artist"}</p>
      <div className="lyrics-badges">
        <span className={`locked-badge${locked ? " locked" : ""}`}>
          {locked ? "Locked by user" : "Not locked"}
        </span>
        {lyrics?.source && (
          <span className="source-badge">Source: {lyrics.source}</span>
        )}
        {lyrics?.synced && <span className="source-badge">Synced</span>}
      </div>
      {error && <div className="error">{error}</div>}
      {message && <div className="success">{message}</div>}
      <div className="lyrics-mode-toggle">
        <button
          className={mode === "plain" ? "active" : ""}
          onClick={() => setMode("plain")}
        >
          Plain Text
        </button>
        <button
          className={mode === "synced" ? "active" : ""}
          onClick={() => setMode("synced")}
        >
          Synced (LRC)
        </button>
      </div>
      {mode === "plain" ? (
        <textarea
          className="markdown-textarea"
          value={plainText}
          onChange={(e) => setPlainText(e.target.value)}
          rows={12}
        />
      ) : (
        <textarea
          className="markdown-textarea"
          value={lrcText}
          onChange={(e) => setLrcText(e.target.value)}
          rows={12}
          placeholder="[00:12.34]First line&#10;[00:15.67]Second line"
        />
      )}
      <div className="lyrics-editor-actions">
        <button className="admin-btn" onClick={handleSave} disabled={saving}>
          {saving ? "Saving…" : "Save (Lock)"}
        </button>
        <button className="admin-btn" onClick={handleFetch} disabled={fetching}>
          {fetching ? "Fetching…" : "Fetch from LRCLIB"}
        </button>
        <button className="admin-btn" onClick={handleExportLrc}>
          Export LRC
        </button>
      </div>
    </div>
  );
}
