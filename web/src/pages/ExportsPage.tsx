/**
 * ExportsPage — export job management.
 *
 * Lists export jobs with status/format/sidecars and provides a form to
 * create new export jobs.
 */
import { useCallback, useEffect, useState } from "react";
import { createExport, getExports } from "../api";
import type { ExportJob } from "../api/types";

export default function ExportsPage() {
  const [exports, setExports] = useState<ExportJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const [itemType, setItemType] = useState("album");
  const [itemId, setItemId] = useState("");
  const [format, setFormat] = useState("");
  const [includeSidecars, setIncludeSidecars] = useState(true);
  const [creating, setCreating] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getExports()
      .then(setExports)
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : String(err)),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Poll while any export is active.
  useEffect(() => {
    const hasActive = exports.some(
      (e) => e.status === "running" || e.status === "pending" || e.status === "queued",
    );
    if (!hasActive) return;
    const interval = setInterval(() => {
      getExports().then(setExports).catch(() => {});
    }, 2000);
    return () => clearInterval(interval);
  }, [exports]);

  const handleCreate = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      if (!itemId.trim()) return;
      setCreating(true);
      setError(null);
      setMessage(null);
      createExport({
        item_type: itemType,
        item_id: itemId.trim(),
        format: format.trim() || undefined,
        include_sidecars: includeSidecars,
      })
        .then((job) => {
          setMessage(`Export ${job.job_id} created.`);
          setItemId("");
          setFormat("");
          load();
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : String(err)),
        )
        .finally(() => setCreating(false));
    },
    [itemType, itemId, format, includeSidecars, load],
  );

  if (loading) return <div className="loading">Loading exports…</div>;

  return (
    <div className="page">
      <h1>Exports</h1>
      {error && <div className="error">{error}</div>}
      {message && <div className="success">{message}</div>}

      <section className="settings-section">
        <h2>Create Export</h2>
        <form className="admin-form" onSubmit={handleCreate}>
          <label className="settings-label">Item type</label>
          <select
            className="text-input"
            value={itemType}
            onChange={(e) => setItemType(e.target.value)}
          >
            <option value="album">Album</option>
            <option value="track">Track</option>
            <option value="playlist">Playlist</option>
          </select>
          <label className="settings-label">Item ID</label>
          <input
            type="text"
            className="text-input"
            value={itemId}
            onChange={(e) => setItemId(e.target.value)}
            placeholder="Item ID"
          />
          <label className="settings-label">Format (optional)</label>
          <input
            type="text"
            className="text-input"
            value={format}
            onChange={(e) => setFormat(e.target.value)}
            placeholder="e.g. flac, mp3-320"
          />
          <label className="settings-label inline">
            <input
              type="checkbox"
              checked={includeSidecars}
              onChange={(e) => setIncludeSidecars(e.target.checked)}
            />{" "}
            Include sidecars (artwork, lyrics, metadata)
          </label>
          <button className="admin-btn" type="submit" disabled={creating || !itemId.trim()}>
            {creating ? "Creating…" : "Create Export"}
          </button>
        </form>
      </section>

      <section className="settings-section">
        <h2>Export Jobs</h2>
        {exports.length === 0 ? (
          <p className="empty">No export jobs yet.</p>
        ) : (
          <table className="admin-table">
            <thead>
              <tr>
                <th>Job ID</th>
                <th>Item</th>
                <th>Format</th>
                <th>Sidecars</th>
                <th>Status</th>
                <th>Progress</th>
              </tr>
            </thead>
            <tbody>
              {exports.map((job) => {
                const isActive =
                  job.status === "running" ||
                  job.status === "pending" ||
                  job.status === "queued";
                return (
                  <tr key={job.job_id}>
                    <td>{job.job_id}</td>
                    <td>
                      {job.item_type} {job.item_id}
                    </td>
                    <td>{job.format ?? "—"}</td>
                    <td>{job.include_sidecars ? "Yes" : "No"}</td>
                    <td>
                      <span className={`tag${isActive ? " accent" : ""}`}>
                        {job.status ?? "—"}
                      </span>
                    </td>
                    <td>
                      {job.progress != null ? `${Math.round(job.progress)}%` : "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
