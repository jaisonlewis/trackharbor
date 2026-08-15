import { useCallback, useEffect, useState } from "react";
import {
  analyzeAudio,
  getAnalysis,
  getTrack,
  overrideAnalysis,
  search,
} from "../api";
import type { AnalysisDetail, TrackSummary } from "../api/types";

export default function AnalysisPage() {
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
    <div className="page analysis-page">
      <h1>Music Intelligence</h1>
      <p className="meta">View and override audio analysis for a track.</p>
      <div className="search-form">
        <input
          className="search-input"
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search for a track by name"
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
      {selectedTrack && <AnalysisDetailPanel track={selectedTrack} />}
    </div>
  );
}

function AnalysisDetailPanel({ track }: { track: TrackSummary }) {
  const [analysis, setAnalysis] = useState<AnalysisDetail | null>(null);
  const [audioFileId, setAudioFileId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [overrideBpm, setOverrideBpm] = useState("");
  const [overrideKey, setOverrideKey] = useState("");
  const [overrideMoods, setOverrideMoods] = useState("");
  const [overrideStyles, setOverrideStyles] = useState("");

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getTrack(track.track_id)
      .then((detail) => {
        setAudioFileId(detail.audio_file_id);
        return getAnalysis(track.track_id);
      })
      .then((data) => {
        setAnalysis(data);
        setOverrideBpm(data.bpm != null ? String(data.bpm) : "");
        setOverrideKey(data.key ?? "");
        setOverrideMoods(data.moods.map((m) => `${m.name}:${m.score}`).join(", "));
        setOverrideStyles(data.styles.map((s) => `${s.name}:${s.score}`).join(", "));
      })
      .catch((e: unknown) => {
        const status = (e as { status?: number })?.status;
        if (status === 404) {
          setError("No analysis found for this track.");
        } else {
          setError(e instanceof Error ? e.message : "Failed to load analysis");
        }
      })
      .finally(() => setLoading(false));
  }, [track]);

  useEffect(() => {
    load();
  }, [load]);

  const handleReanalyze = useCallback(() => {
    if (audioFileId == null) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    analyzeAudio(audioFileId)
      .then(() => {
        setMessage("Re-analysis triggered.");
        load();
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setBusy(false));
  }, [audioFileId, load]);

  const handleOverride = useCallback(() => {
    setBusy(true);
    setError(null);
    setMessage(null);
    const moods = overrideMoods
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean)
      .map((pair) => {
        const [name, score] = pair.split(":");
        return { name: name?.trim() ?? "", score: Number(score?.trim() ?? 0) };
      });
    const styles = overrideStyles
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean)
      .map((pair) => {
        const [name, score] = pair.split(":");
        return { name: name?.trim() ?? "", score: Number(score?.trim() ?? 0) };
      });
    overrideAnalysis(track.track_id, {
      bpm: overrideBpm ? Number(overrideBpm) : undefined,
      key: overrideKey || undefined,
      moods: moods.length > 0 ? moods : undefined,
      styles: styles.length > 0 ? styles : undefined,
    })
      .then((data) => {
        setAnalysis(data);
        setMessage("Override applied.");
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setBusy(false));
  }, [track, overrideBpm, overrideKey, overrideMoods, overrideStyles]);

  if (loading) return <div className="loading">Loading analysis…</div>;
  if (error && !analysis) return <div className="error">{error}</div>;

  return (
    <div className="analysis-detail">
      <h2>{track.title}</h2>
      <p className="meta">{track.artist ?? "Unknown artist"}</p>
      {analysis?.overridden && <span className="override-badge">Overridden</span>}
      {error && <div className="error">{error}</div>}
      {message && <div className="success">{message}</div>}
      <button className="admin-btn" onClick={handleReanalyze} disabled={busy || audioFileId == null}>
        {busy ? "Working…" : "Re-analyze"}
      </button>
      {analysis && (
        <>
          <div className="analysis-meters">
            <Meter label="BPM" value={analysis.bpm} />
            <Meter label="Key" value={analysis.key} />
            <Meter label="Loudness" value={analysis.loudness != null ? `${analysis.loudness} dB` : null} />
            <Meter label="Valence" value={analysis.valence} max={1} />
            <Meter label="Arousal" value={analysis.arousal} max={1} />
            <Meter label="Danceability" value={analysis.danceability} max={1} />
            <Meter label="Party Score" value={analysis.party_score} max={1} />
          </div>
          <div className="analysis-moods">
            <h3>Moods</h3>
            {analysis.moods.length === 0 ? (
              <p className="empty">No moods.</p>
            ) : (
              analysis.moods.map((mood) => (
                <div key={mood.name} className="mood-bar">
                  <span className="mood-label">{mood.name}</span>
                  <div className="mood-track">
                    <div className="mood-fill" style={{ width: `${Math.round(mood.score * 100)}%` }} />
                  </div>
                  <span className="mood-value">{(mood.score * 100).toFixed(0)}%</span>
                </div>
              ))
            )}
          </div>
          <div className="analysis-styles">
            <h3>Styles</h3>
            {analysis.styles.length === 0 ? (
              <p className="empty">No styles.</p>
            ) : (
              <div className="style-badges">
                {analysis.styles.map((style) => (
                  <span key={style.name} className="style-badge">
                    {style.name}
                  </span>
                ))}
              </div>
            )}
          </div>
          {analysis.embedding && (
            <div className="embedding-info">
              <h3>Embedding</h3>
              <p className="meta">
                Dimension: {analysis.embedding.dimension} · Model: {analysis.embedding.model_version}
              </p>
            </div>
          )}
          <div className="analysis-provenance">
            <h3>Provenance</h3>
            <p className="meta">Model version: {analysis.model_version ?? "—"}</p>
            <pre className="json-preview">
              {JSON.stringify(analysis.provenance, null, 2)}
            </pre>
          </div>
          <div className="override-form">
            <h3>Override</h3>
            <label className="settings-label">BPM</label>
            <input
              className="text-input"
              type="number"
              value={overrideBpm}
              onChange={(e) => setOverrideBpm(e.target.value)}
            />
            <label className="settings-label">Key</label>
            <input
              className="text-input"
              type="text"
              value={overrideKey}
              onChange={(e) => setOverrideKey(e.target.value)}
            />
            <label className="settings-label">Moods (name:score, comma-separated)</label>
            <input
              className="text-input"
              type="text"
              value={overrideMoods}
              onChange={(e) => setOverrideMoods(e.target.value)}
            />
            <label className="settings-label">Styles (name:score, comma-separated)</label>
            <input
              className="text-input"
              type="text"
              value={overrideStyles}
              onChange={(e) => setOverrideStyles(e.target.value)}
            />
            <button className="admin-btn" onClick={handleOverride} disabled={busy}>
              {busy ? "Saving…" : "Apply Override"}
            </button>
          </div>
        </>
      )}
    </div>
  );
}

function Meter({
  label,
  value,
  max,
}: {
  label: string;
  value: number | string | null;
  max?: number;
}) {
  if (value == null) return null;
  const numeric = typeof value === "number" ? value : null;
  return (
    <div className="meter">
      <span className="meter-label">{label}</span>
      <span className="meter-value">{String(value)}</span>
      {numeric != null && max != null && (
        <div className="meter-track">
          <div className="meter-fill" style={{ width: `${Math.round((numeric / max) * 100)}%` }} />
        </div>
      )}
    </div>
  );
}
