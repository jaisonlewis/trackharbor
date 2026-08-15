/**
 * Wantlist page — a wishlist of music to buy or add to the collection.
 *
 * Features:
 * - Listen & Identify: record from microphone, identify via AcoustID
 * - Manual entry: add a song by hand
 * - Manage entries: mark as acquired, add notes, delete
 * - See if a track is already in your library
 */

import { useCallback, useEffect, useRef, useState } from "react";
import {
  createWantlistEntry,
  deleteWantlistEntry,
  getWantlist,
  identifyAudio,
  updateWantlistEntry,
  type IdentifyResponse,
  type WantlistEntry,
} from "../api";

type Tab = "listen" | "manual" | "list";

export default function WantlistPage() {
  const [tab, setTab] = useState<Tab>("listen");
  const [entries, setEntries] = useState<WantlistEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Listen tab state
  const [recording, setRecording] = useState(false);
  const [identifying, setIdentifying] = useState(false);
  const [identifyResult, setIdentifyResult] = useState<IdentifyResponse | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  // Manual entry form
  const [manualTitle, setManualTitle] = useState("");
  const [manualArtist, setManualArtist] = useState("");
  const [manualNote, setManualNote] = useState("");

  const loadEntries = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const resp = await getWantlist();
      setEntries(resp.items);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadEntries();
  }, [loadEntries]);

  // --- Microphone recording ---

  const startRecording = async () => {
    setError(null);
    setIdentifyResult(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream, { mimeType: "audio/webm" });
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, { type: "audio/webm" });
        identifyBlob(blob);
      };
      recorder.start();
      mediaRecorderRef.current = recorder;
      setRecording(true);
    } catch (e) {
      setError(`Microphone access failed: ${e}`);
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
    setRecording(false);
  };

  const identifyBlob = async (blob: Blob) => {
    setIdentifying(true);
    setError(null);
    try {
      const result = await identifyAudio(blob);
      setIdentifyResult(result);
    } catch (e) {
      setError(`Identification failed: ${e}`);
    } finally {
      setIdentifying(false);
    }
  };

  const addToWantlistFromIdentify = async () => {
    if (!identifyResult || !identifyResult.identified) return;
    try {
      await createWantlistEntry({
        title: identifyResult.title || undefined,
        artist: identifyResult.artist || undefined,
        musicbrainz_recording_id: identifyResult.musicbrainz_recording_id || undefined,
        note: "Identified via microphone",
      });
      setIdentifyResult(null);
      await loadEntries();
      setTab("list");
    } catch (e) {
      setError(`Failed to add: ${e}`);
    }
  };

  const addManualEntry = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!manualTitle && !manualArtist) return;
    try {
      await createWantlistEntry({
        title: manualTitle || undefined,
        artist: manualArtist || undefined,
        note: manualNote || undefined,
      });
      setManualTitle("");
      setManualArtist("");
      setManualNote("");
      await loadEntries();
      setTab("list");
    } catch (e) {
      setError(`Failed to add: ${e}`);
    }
  };

  const markAcquired = async (id: number) => {
    try {
      await updateWantlistEntry(id, { status: "acquired" });
      await loadEntries();
    } catch (e) {
      setError(`Failed to update: ${e}`);
    }
  };

  const removeEntry = async (id: number) => {
    if (!confirm("Remove this entry from your wantlist?")) return;
    try {
      await deleteWantlistEntry(id);
      await loadEntries();
    } catch (e) {
      setError(`Failed to delete: ${e}`);
    }
  };

  return (
    <div className="wantlist-page">
      <h1>Wantlist</h1>
      <p className="page-subtitle">
        Music you want to buy or add to your collection. Use your microphone to identify a song
        playing nearby, or add entries manually.
      </p>

      <div className="wantlist-tabs">
        <button
          className={tab === "listen" ? "active" : ""}
          onClick={() => setTab("listen")}
        >
          Listen &amp; Identify
        </button>
        <button
          className={tab === "manual" ? "active" : ""}
          onClick={() => setTab("manual")}
        >
          Add Manually
        </button>
        <button
          className={tab === "list" ? "active" : ""}
          onClick={() => setTab("list")}
        >
          My Wantlist ({entries.length})
        </button>
      </div>

      {error && <div className="error-banner">{error}</div>}

      {tab === "listen" && (
        <div className="wantlist-listen">
          <div className="listen-controls">
            {!recording ? (
              <button
                className="listen-btn"
                onClick={startRecording}
                disabled={identifying}
              >
                Start Listening
              </button>
            ) : (
              <button className="listen-btn recording" onClick={stopRecording}>
                Stop &amp; Identify
              </button>
            )}
            {recording && (
              <span className="recording-indicator">
                <span className="pulse" /> Recording...
              </span>
            )}
            {identifying && <span className="identifying">Identifying...</span>}
          </div>

          {identifyResult && (
            <div className="identify-result">
              {identifyResult.identified ? (
                <>
                  <h3>Identified!</h3>
                  <div className="identify-card">
                    <div className="identify-field">
                      <strong>Title:</strong> {identifyResult.title}
                    </div>
                    {identifyResult.artist && (
                      <div className="identify-field">
                        <strong>Artist:</strong> {identifyResult.artist}
                      </div>
                    )}
                    {identifyResult.score !== null && (
                      <div className="identify-field">
                        <strong>Confidence:</strong> {(identifyResult.score * 100).toFixed(0)}%
                      </div>
                    )}
                    {identifyResult.in_library && (
                      <div className="identify-field in-library">
                        Already in your library
                      </div>
                    )}
                    <div className="identify-actions">
                      <button onClick={addToWantlistFromIdentify}>
                        Add to Wantlist
                      </button>
                      <button onClick={() => setIdentifyResult(null)}>Dismiss</button>
                    </div>
                  </div>
                </>
              ) : (
                <div className="identify-error">
                  <p>Could not identify: {identifyResult.error}</p>
                </div>
              )}
            </div>
          )}

          <div className="listen-help">
            <p>
              <strong>How it works:</strong> Press "Start Listening" and hold your phone near
              the speaker for 5-30 seconds. TrackHarbor generates an audio fingerprint and
              looks it up via AcoustID (an open-source acoustic fingerprint database).
            </p>
            <p>
              Requires <code>fpcalc</code> (Chromaprint) installed on the server and an
              AcoustID API key configured.
            </p>
          </div>
        </div>
      )}

      {tab === "manual" && (
        <form className="wantlist-manual" onSubmit={addManualEntry}>
          <div className="form-field">
            <label>Title</label>
            <input
              type="text"
              value={manualTitle}
              onChange={(e) => setManualTitle(e.target.value)}
              placeholder="Song title"
            />
          </div>
          <div className="form-field">
            <label>Artist</label>
            <input
              type="text"
              value={manualArtist}
              onChange={(e) => setManualArtist(e.target.value)}
              placeholder="Artist name"
            />
          </div>
          <div className="form-field">
            <label>Note</label>
            <textarea
              value={manualNote}
              onChange={(e) => setManualNote(e.target.value)}
              placeholder="Where you heard it, why you want it, etc."
              rows={3}
            />
          </div>
          <button type="submit" disabled={!manualTitle && !manualArtist}>
            Add to Wantlist
          </button>
        </form>
      )}

      {tab === "list" && (
        <div className="wantlist-list">
          {loading && <p>Loading...</p>}
          {!loading && entries.length === 0 && (
            <p className="empty-state">Your wantlist is empty. Add music you want to acquire!</p>
          )}
          {entries.map((entry) => (
            <div key={entry.id} className={`wantlist-card status-${entry.status}`}>
              <div className="wantlist-card-info">
                <div className="wantlist-card-title">
                  {entry.title || "Unknown Title"}
                </div>
                <div className="wantlist-card-artist">
                  {entry.artist || "Unknown Artist"}
                  {entry.album && ` — ${entry.album}`}
                </div>
                {entry.note && <div className="wantlist-card-note">{entry.note}</div>}
                <div className="wantlist-card-meta">
                  {entry.source === "identify" && (
                    <span className="badge">Identified</span>
                  )}
                  {entry.in_library && (
                    <span className="badge badge-green">In Library</span>
                  )}
                  {entry.status === "acquired" && (
                    <span className="badge badge-blue">Acquired</span>
                  )}
                  {entry.acoustid_score !== null && (
                    <span className="badge">
                      {(entry.acoustid_score * 100).toFixed(0)}% match
                    </span>
                  )}
                </div>
              </div>
              <div className="wantlist-card-actions">
                {entry.status !== "acquired" && (
                  <button onClick={() => markAcquired(entry.id)}>Mark Acquired</button>
                )}
                <button className="danger" onClick={() => removeEntry(entry.id)}>
                  Remove
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
